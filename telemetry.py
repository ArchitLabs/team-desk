"""Traces: what Team Desk did on each call, and how long
each part took.

The MCP SDK already makes a span for every message
Team Desk handles (`tools/call search_all`, ...): its
OpenTelemetry middleware is on by default. With no
exporter the spans go nowhere and cost nothing. This
file adds the other half, only when a tracing backend
is set, the standard OpenTelemetry way:

    OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
    OTEL_SERVICE_NAME=team-desk

and Team Desk's own spans for what the SDK can't see:
each request to GitHub or Jira (the SDK's spans stop at
the tool; its HTTP client is httpx2, which OpenTelemetry's
httpx instrumentation doesn't see).

A span names what happened, never who asked: no user,
no token, no ticket text. Who did what is in the audit
record (audit.py), which keeps the trace id.
"""
import logging
import os
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.trace import SpanKind, StatusCode

tracer = trace.get_tracer("team-desk")


def setup() -> bool:
    """Send spans to the backend OTEL_EXPORTER_OTLP_ENDPOINT
    names. Not set: nothing is sent (the SDK's spans stay
    free). True: spans are being sent."""
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return False
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter)
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import (
        BatchSpanProcessor)

    # the service's name from OTEL_SERVICE_NAME
    provider = TracerProvider(resource=Resource.create())
    # in batches, off the request's path: the endpoint
    # from OTEL_EXPORTER_OTLP_ENDPOINT (+ /v1/traces)
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return True


def trace_id() -> str | None:
    """The id of the trace this code runs in (32 hex
    digits, as a tracing backend shows it); None outside
    one."""
    ctx = trace.get_current_span().get_span_context()
    return f"{ctx.trace_id:032x}" if ctx.is_valid else None


class TraceIds(logging.Filter):
    """Puts the trace id in every log record, so a log
    line leads to its trace ("-" outside one)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = trace_id() or "-"
        return True


@contextmanager
def outbound(system: str, host: str, method: str, path: str):
    """A span around one request to a ticket system:
    `GitHub GET /issues/8/comments`. The path holds no
    secret (tokens ride in headers, never recorded)."""
    with tracer.start_as_current_span(
            f"{system} {method} {path}", kind=SpanKind.CLIENT,
            attributes={"http.request.method": method,
                        "url.path": path,
                        "server.address": host}) as span:
        try:
            yield span
        except Exception as e:
            span.set_status(StatusCode.ERROR, type(e).__name__)
            raise
