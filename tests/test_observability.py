"""What Team Desk did, and for whom: traces and the audit
record.

The spans are kept in memory here (no tracing backend,
no network): the SDK's span for each call, Team Desk's
span for each request to the ticket system inside it,
and the client's span joined to the server's by the
trace context in _meta. The audit record is checked
over HTTP with signed tokens, the way a signed-in
person calls Team Desk."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter)
from opentelemetry.trace import SpanKind

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

import audit
import server
import telemetry
from test_access import DEV, FILE, META, URL, VIEWER, call, http  # noqa: F401

pytestmark = pytest.mark.anyio

REAL_HTTP = httpx2.AsyncClient   # before a fixture fakes it

KEPT = InMemorySpanExporter()
_provider = TracerProvider()
_provider.add_span_processor(SimpleSpanProcessor(KEPT))
trace.set_tracer_provider(_provider)


@pytest.fixture
def spans():
    """The spans this test made, as a tracing backend
    would receive them."""
    KEPT.clear()
    yield KEPT
    KEPT.clear()


def named(spans, prefix):
    return [s for s in spans.get_finished_spans()
            if s.name.startswith(prefix)]


# ── Traces ──────────────────────────────────────────

async def test_every_tool_call_is_a_span(client, spans):
    """The SDK's own span, with no code in Team Desk:
    named after the method and the tool, with the GenAI
    attributes."""
    await client.call_tool("search_tickets", {"text": "VAT"})
    span, = named(spans, "tools/call search_tickets")
    assert span.kind == SpanKind.SERVER
    assert span.attributes["mcp.method.name"] == "tools/call"
    assert span.attributes["gen_ai.operation.name"] == "execute_tool"
    assert span.attributes["gen_ai.tool.name"] == "search_tickets"


async def test_each_request_to_the_system_is_a_span_inside_it(
        client, system, spans):
    await client.call_tool("search_tickets", {"text": "VAT"})
    tool, = named(spans, "tools/call search_tickets")
    calls = named(spans, "GitHub " if system == "github"
                  else "Jira ")
    assert calls, [s.name for s in spans.get_finished_spans()]
    for c in calls:
        assert c.kind == SpanKind.CLIENT
        assert c.context.trace_id == tool.context.trace_id
        assert c.parent.span_id == tool.context.span_id


async def test_the_client_and_the_server_share_one_trace(
        system, spans):
    """Over Streamable HTTP, the SDK's client sends its
    trace context in the request's _meta (traceparent),
    so the server's span is the child of the client's."""
    app = server.mcp.streamable_http_app(
        transport_security=server.LOCAL)
    asgi = httpx2.ASGITransport(app=app)
    async with server.mcp.session_manager.run():
        async with REAL_HTTP(transport=asgi) as http2:
            async with Client(streamable_http_client(
                    URL, http_client=http2)) as c:
                await c.call_tool("search_tickets", {"text": "VAT"})
    sent, = named(spans, "MCP send tools/call search_tickets")
    tool, = named(spans, "tools/call search_tickets")
    assert sent.kind == SpanKind.CLIENT
    assert tool.context.trace_id == sent.context.trace_id
    assert tool.parent.span_id == sent.context.span_id


async def test_a_span_names_no_one(client, spans):
    """Who asked is in the audit record, never in a span."""
    await client.call_tool("search_tickets", {"text": "VAT"})
    for s in spans.get_finished_spans():
        text = json.dumps(dict(s.attributes or {}))
        assert "local" not in text and "Bearer" not in text


def test_a_log_line_names_its_trace(spans):
    import logging
    record = logging.LogRecord("t", logging.INFO, "", 0, "x",
                               None, None)
    telemetry.TraceIds().filter(record)
    assert record.trace_id == "-"
    with trace.get_tracer("t").start_as_current_span("s") as s:
        telemetry.TraceIds().filter(record)
    assert record.trace_id == f"{s.get_span_context().trace_id:032x}"


def test_no_backend_nothing_is_sent():
    """Without OTEL_EXPORTER_OTLP_ENDPOINT, setup sends
    nothing; with it, spans go to that endpoint."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("OTEL_")}
    code = ("import telemetry; from opentelemetry import trace; "
            "print(telemetry.setup(), "
            "type(trace.get_tracer_provider()).__name__)")
    off = subprocess.run([sys.executable, "-c", code], env=env,
                         capture_output=True, text=True, check=True)
    assert off.stdout.split() == ["False", "ProxyTracerProvider"]
    on = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True,
        check=True, env=env | {
            "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:9",
            "OTEL_SERVICE_NAME": "team-desk"})
    assert on.stdout.split() == ["True", "TracerProvider"]


def test_the_tracing_backend_runs_beside_team_desk():
    """compose.yaml: Jaeger beside the copies, which send
    their spans to it; its page only on the server itself
    (an ssh tunnel reaches it), never public."""
    compose = Path("compose.yaml").read_text()
    jaeger = compose.split("\n  jaeger:\n")[1].split("\n\n")[0]
    assert "image: jaegertracing/jaeger:" in jaeger
    assert '- "127.0.0.1:16686:16686"' in jaeger
    assert jaeger.count("- \"") == 1        # no other port
    copies = compose.split("\n  teamdesk:\n")[1].split("\n\n")[0]
    assert "OTEL_EXPORTER_OTLP_ENDPOINT: http://jaeger:4318" in copies
    assert "OTEL_SERVICE_NAME: team-desk" in copies
    assert "TEAMDESK_AUDIT_FILE: /var/lib/team-desk/" in copies


async def test_search_all_reads_its_tickets_at_once(
        client, monkeypatch):
    """The slow search, fixed from its trace: the comments
    of a batch of tickets are read at the same time, and
    the matches and pages are the same as before."""
    import anyio
    reading = most = 0
    real = server.comments_of

    async def counted(t):
        nonlocal reading, most
        reading += 1
        most = max(most, reading)
        await anyio.sleep(0.01)
        try:
            return await real(t)
        finally:
            reading -= 1

    monkeypatch.setattr(server, "comments_of", counted)
    page = await client.call_tool("search_all", {"text": "finance"})
    assert [t["number"] for t in page.structured_content["tickets"]] == [8]
    assert most > 1   # one after another, it would be 1


async def test_its_trace_shows_the_requests_side_by_side(
        client, system, spans, monkeypatch):
    if system != "github":
        pytest.skip("GitHub's requests, by name")
    import anyio
    import fakes

    async def slow_github(request):   # each answer takes a while
        await anyio.sleep(0.02)
        return fakes.github(request)

    monkeypatch.setattr(httpx2, "AsyncClient", lambda **kw: REAL_HTTP(
        transport=httpx2.MockTransport(slow_github), **kw))
    await client.call_tool("search_all", {"text": "finance"})
    reads = named(spans, "GitHub GET /issues/")
    assert len(reads) == 5   # every ticket's comments
    first_end = min(s.end_time for s in reads)
    assert all(s.start_time < first_end for s in reads)


# ── The audit record ────────────────────────────────

async def file_it(http, bearer):
    """create_ticket to the end: the priority form
    answered high, as the user would."""
    result = await call(http, bearer, "create_ticket", **FILE)
    while result.get("resultType") == "input_required":
        answers = {key: {"action": "accept",
                         "content": {"priority": "high"}}
                   for key in result["inputRequests"]}
        body = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "create_ticket",
                           "arguments": FILE, "_meta": META,
                           "inputResponses": answers,
                           "requestState": result["requestState"]}}
        reply = await http.post(URL, json=body, headers={
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2026-07-28",
            "Mcp-Method": "tools/call", "Mcp-Name": "create_ticket",
            "Authorization": f"Bearer {bearer}"})
        result = reply.json()["result"]
    return result


def records(audit_file):
    return [json.loads(t) for t in
            audit_file.read_text().splitlines()]


async def test_a_write_is_audited_with_who_asked(http, audit_file):
    result = await file_it(http, DEV)
    number = result["structuredContent"]["number"]
    r, = records(audit_file)
    assert (r["user"], r["roles"], r["tool"], r["ticket"]) == (
        "demo-developer", ["developer"], "create_ticket", number)
    assert r["outcome"] == "filed (dry run)"
    assert r["title"] == FILE["title"]
    assert audit.who_filed(number) == [r]


async def test_a_refused_write_is_audited_too(http, audit_file):
    await call(http, VIEWER, "create_ticket", **FILE)
    r, = records(audit_file)
    assert (r["user"], r["tool"], r["outcome"]) == (
        "demo-viewer", "create_ticket", "refused: no role to write")


async def test_reads_are_not_audited(http, audit_file):
    await call(http, VIEWER, "list_tickets")
    await call(http, DEV, "search_tickets", text="VAT")
    assert not audit_file.exists()


async def test_the_record_leads_to_the_trace(http, audit_file, spans):
    await file_it(http, DEV)
    r, = records(audit_file)
    filed = named(spans, "tools/call create_ticket")[-1]
    assert r["trace_id"] == f"{filed.context.trace_id:032x}"


async def test_the_record_holds_no_token_and_no_text(http, audit_file):
    await file_it(http, DEV)
    text = audit_file.read_text()
    assert DEV not in text and "Bearer" not in text
    assert FILE["description"] not in text


async def test_the_record_names_the_client_as_it_names_itself(
        client, audit_file):
    """In memory, the SDK's own client sends its clientInfo."""
    await client.call_tool("create_ticket", {
        "title": "VAT export times out",
        "description": "Large invoices time out."})
    r, = records(audit_file)
    assert r["user"] == "local"      # no sign-in: who started it
    assert r["client"] and r["client"].startswith("mcp")


def test_who_filed_answers_from_the_record(audit_file):
    audit.record("create_ticket", "demo-developer", {"developer"},
                 "filed", 101, "VAT export times out")
    out = subprocess.run([sys.executable, "audit.py", "101"],
                         env=os.environ | {"TEAMDESK_AUDIT_FILE": str(audit_file)},
                         capture_output=True, text=True, check=True)
    assert out.stdout.startswith("#101 filed by demo-developer (developer)")
