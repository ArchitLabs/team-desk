"""A client of Team Desk's own.

`uv run client.py` starts Team Desk, lists its tools
and calls one: no model anywhere. With TEAMDESK_URL set
(http://127.0.0.1:8000/mcp), it connects to a Team Desk
that is already running instead.
`uv run client.py ask "..."` puts Claude in the loop,
by hand: the tools go to Claude, Claude asks for a
call, this script makes it.
`uv run client.py search finance` searches every
ticket, comments included (search_all), page by page.

With OTEL_EXPORTER_OTLP_ENDPOINT set, this client's own
spans go to that tracing backend too, and the SDK puts
the trace context in each request's _meta, so Team
Desk's spans join the client's trace.
"""
import json
import os
import sys
from pathlib import Path

import anyio
from anthropic import Anthropic
from mcp import Client, StdioServerParameters
from mcp.types import TextContent

# Team Desk at a URL, when TEAMDESK_URL names one:
# Streamable HTTP. Otherwise one folder up, run as a
# subprocess: stdio. Client works out which from the type.
TEAM_DESK = os.environ.get("TEAMDESK_URL") or (
    StdioServerParameters(
        command="uv", args=["run", "server.py"],
        cwd=Path(__file__).resolve().parent.parent))


async def tour() -> None:
    async with Client(TEAM_DESK) as client:
        print("protocol", client.protocol_version)
        listed = await client.list_tools()
        for tool in listed.tools:
            print("tool", tool.name)
        result = await client.call_tool(
            "search_tickets", {"text": "VAT"})
        print("is_error", result.is_error)
        for t in result.structured_content["result"]:
            print(f"#{t['number']} {t['title']}")


def text(result) -> str:
    """What a model reads of a result: its text."""
    return "\n".join(b.text for b in result.content
                     if isinstance(b, TextContent))


MODEL = "claude-haiku-5-5"
# its price a million tokens (platform.claude.com, 12 Dec 2026)
IN, OUT = 0.10, 0.50


def bill(usage, so_far: float) -> float:
    """The running bill: what the requests cost so far."""
    so_far += (usage.input_tokens * IN
               + usage.output_tokens * OUT) / 1e6
    print(f"  bill so far ${so_far:.6f} ({usage.input_tokens}"
          f" in, {usage.output_tokens} out)")
    return so_far


TURNS = 10   # a question that never settles still ends


def traced():
    """This client's spans, sent to the backend that
    OTEL_EXPORTER_OTLP_ENDPOINT names (the service name
    from OTEL_SERVICE_NAME); None: not set, none sent."""
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return None
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter)
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    provider = TracerProvider(resource=Resource.create())
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider


async def search(words: str) -> None:
    """search_all to the last page, as one trace."""
    from opentelemetry import trace
    tracer = trace.get_tracer("team-desk-client")
    with tracer.start_as_current_span(f"search {words}") as span:
        async with Client(TEAM_DESK) as client:
            cursor, pages = None, 0
            while True:
                args = {"text": words}
                if cursor:
                    args["cursor"] = cursor
                result = await client.call_tool("search_all",
                                                args)
                pages += 1
                found = result.structured_content
                for t in found["tickets"]:
                    print(f"#{t['number']} {t['title']}")
                cursor = found.get("next_cursor")
                if not cursor:
                    break
        ctx = span.get_span_context()
        print(f"{pages} page(s); trace {ctx.trace_id:032x}")


async def ask(question: str) -> None:
    claude = Anthropic()   # reads ANTHROPIC_API_KEY
    async with Client(TEAM_DESK) as client:
        listed = await client.list_tools()
        tools = [{"name": t.name,
                  "description": t.description,
                  "input_schema": t.input_schema}
                 for t in listed.tools]
        messages = [{"role": "user", "content": question}]
        sent = calls = 0
        cost = 0.0
        for _ in range(TURNS):
            reply = claude.messages.create(
                model=MODEL, max_tokens=10000,
                tools=tools, messages=messages)
            sent += 1
            cost = bill(reply.usage, cost)
            if reply.stop_reason != "tool_use":
                break
            # Claude only asks: this script runs the call
            messages.append({"role": "assistant",
                             "content": reply.content})
            results = []
            for use in reply.content:
                if use.type != "tool_use":
                    continue
                print("Claude asks:", use.name,
                      json.dumps(use.input))
                result = await client.call_tool(
                    use.name, use.input)
                calls += 1
                print("  Team Desk ran it, is_error",
                      result.is_error)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": use.id,
                    "content": text(result),
                    "is_error": result.is_error})
            messages.append({"role": "user",
                             "content": results})
        for block in reply.content:
            if block.type == "text":
                print(block.text)
        print(f"requests to Claude: {sent}, "
              f"tool calls to Team Desk: {calls}")


if __name__ == "__main__":
    provider = traced()
    if sys.argv[1:2] == ["ask"]:
        anyio.run(ask, " ".join(sys.argv[2:]))
    elif sys.argv[1:2] == ["search"]:
        anyio.run(search, " ".join(sys.argv[2:]))
    else:
        anyio.run(tour)
    if provider:
        provider.shutdown()   # send what is still waiting
