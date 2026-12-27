"""
BankCore — Day 20: Distributed Tracer
=======================================
Tracks requests as they flow through BankCore's microservices.

A Trace is a tree of Spans:
  - Trace: the entire journey of one request (e.g. one transfer)
  - Span: one unit of work within the trace (e.g. GET /accounts/{id})

Each span records:
  - service name, operation name
  - start time, end time, duration
  - parent span ID (for tree reconstruction)
  - tags: key-value metadata (http.status, db.table, etc.)
  - error flag

Trace context propagation (for HTTP headers):
  - X-Trace-ID: shared across all services for one request
  - X-Span-ID: current span, becomes parent for downstream calls

Usage:
    tracer = Tracer("account-service")

    with tracer.start_span("GET /accounts/{id}") as span:
        span.set_tag("account_id", account_id)
        result = do_work()
        span.set_tag("http.status", 200)
    # span auto-finished on context exit

    # Access the completed trace
    trace = tracer.get_trace(trace_id)
"""

from __future__ import annotations
import threading
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

TRACE_HEADER = "X-Trace-ID"
SPAN_HEADER  = "X-Span-ID"


# ---------------------------------------------------------------------------
# Span
# ---------------------------------------------------------------------------

@dataclass
class Span:
    """
    A single timed operation within a trace.
    Represents one unit of work: one HTTP call, one DB query, one cache lookup.
    """
    span_id:    str
    trace_id:   str
    operation:  str
    service:    str
    parent_id:  Optional[str] = None
    started_at: float         = field(default_factory=time.monotonic)
    finished_at: Optional[float] = None
    tags:       dict          = field(default_factory=dict)
    error:      bool          = False
    error_msg:  str           = ""

    @property
    def duration_ms(self) -> float:
        if self.finished_at is None:
            return (time.monotonic() - self.started_at) * 1000
        return (self.finished_at - self.started_at) * 1000

    @property
    def is_finished(self) -> bool:
        return self.finished_at is not None

    def finish(self) -> None:
        self.finished_at = time.monotonic()

    def set_tag(self, key: str, value) -> "Span":
        self.tags[key] = value
        return self

    def set_error(self, message: str) -> "Span":
        self.error     = True
        self.error_msg = message
        return self

    def to_dict(self) -> dict:
        return {
            "span_id":     self.span_id,
            "trace_id":    self.trace_id,
            "parent_id":   self.parent_id,
            "operation":   self.operation,
            "service":     self.service,
            "duration_ms": round(self.duration_ms, 2),
            "error":       self.error,
            "error_msg":   self.error_msg,
            "tags":        self.tags,
        }


# ---------------------------------------------------------------------------
# Trace
# ---------------------------------------------------------------------------

@dataclass
class Trace:
    """Collection of spans for one request."""
    trace_id:   str
    spans:      list[Span] = field(default_factory=list)
    created_at: datetime   = field(default_factory=datetime.now)

    def add_span(self, span: Span) -> None:
        self.spans.append(span)

    @property
    def total_duration_ms(self) -> float:
        """
        From the first start to the last end. Adding the spans up would
        count a step twice: once by itself, once inside its parent.
        """
        if not self.spans:
            return 0.0
        now   = time.monotonic()
        start = min(s.started_at for s in self.spans)
        end   = max(s.finished_at or now for s in self.spans)
        return (end - start) * 1000

    @property
    def root_span(self) -> Optional[Span]:
        """The first span whose parent is not here (none, or in another service)."""
        known = {s.span_id for s in self.spans}
        return next((s for s in self.spans if s.parent_id not in known), None)

    def tree(self) -> str:
        """The whole story, one indented line per step."""
        known = {s.span_id for s in self.spans}
        lines: list[str] = []

        def add(span: Span, depth: int) -> None:
            lines.append("   " * depth + f"{span.service} | {span.operation}")
            for child in self.spans:
                if child.parent_id == span.span_id:
                    add(child, depth + 1)

        for span in self.spans:
            if span.parent_id not in known:
                add(span, 0)
        return "\n".join(lines)

    @property
    def has_errors(self) -> bool:
        return any(s.error for s in self.spans)

    @property
    def error_spans(self) -> list[Span]:
        return [s for s in self.spans if s.error]

    def span_count(self) -> int:
        return len(self.spans)

    def to_dict(self) -> dict:
        return {
            "trace_id":          self.trace_id,
            "span_count":        self.span_count(),
            "total_duration_ms": round(self.total_duration_ms, 2),
            "has_errors":        self.has_errors,
            "spans":             [s.to_dict() for s in self.spans],
        }

    def summary(self) -> str:
        root = self.root_span
        op   = root.operation if root else "unknown"
        return (
            f"Trace({self.trace_id[:8]}) "
            f"op={op} "
            f"spans={self.span_count()} "
            f"duration={self.total_duration_ms:.1f}ms "
            f"{'ERROR' if self.has_errors else 'OK'}"
        )


def assemble(trace_id: str, *tracers: "Tracer") -> Trace:
    """
    Put back together a story told by several services: each one only
    keeps its own steps. This is the job of tools such as Jaeger.
    """
    spans = [
        span for tracer in tracers
        if (trace := tracer.get_trace(trace_id)) is not None
        for span in trace.spans
    ]
    return Trace(trace_id, sorted(spans, key=lambda s: s.started_at))


# ---------------------------------------------------------------------------
# Tracer
# ---------------------------------------------------------------------------

# The step in progress. Shared by all tracers of a program, separate for
# each thread or task: a call made during a step belongs to that step.
_active_span: ContextVar[Optional[Span]] = ContextVar("active_span", default=None)


def outgoing_headers() -> dict:
    """What to send along with a request, so the next service continues the story."""
    span = _active_span.get()
    if span is None:
        return {}
    return {TRACE_HEADER: span.trace_id, SPAN_HEADER: span.span_id}


class Tracer:
    """
    Distributed tracer for one microservice.

    A span opened while another one is active joins the same trace,
    with that span as its parent. Only the most recent traces are kept.

    Usage:
        tracer = Tracer("transaction-service")

        # As context manager (recommended)
        with tracer.start_span("transfer") as span:
            span.set_tag("amount", 500.0)
            # nested span automatically gets parent_id
            with tracer.start_span("GET /accounts/{id}") as child:
                child.set_tag("account_id", "ACC-001")
    """

    def __init__(self, service_name: str, max_traces: int = 1000) -> None:
        self._service    = service_name
        self._max_traces = max_traces
        self._traces:    dict[str, Trace] = {}
        self._lock       = threading.Lock()

    def new_trace(self) -> str:
        """Create a new trace and return its ID."""
        trace_id = str(uuid.uuid4())[:12].upper()
        with self._lock:
            self._remember(trace_id)
        return trace_id

    def _remember(self, trace_id: str) -> Trace:
        """Find or create a trace, forgetting the oldest one if needed."""
        if trace_id not in self._traces:
            while len(self._traces) >= self._max_traces:
                del self._traces[next(iter(self._traces))]
            self._traces[trace_id] = Trace(trace_id=trace_id)
        return self._traces[trace_id]

    def start_span(
        self,
        operation: str,
        trace_id:  Optional[str] = None,
        parent_id: Optional[str] = None,
    ) -> "SpanContext":
        """
        Start a span. Use as a context manager for automatic finish.

        If no trace_id provided, joins the active trace, or creates one.
        If no parent_id provided, uses the active span of the same trace.
        """
        active = _active_span.get()
        if trace_id is None:
            trace_id = active.trace_id if active else self.new_trace()
        if parent_id is None and active is not None and active.trace_id == trace_id:
            parent_id = active.span_id

        span = Span(
            span_id=str(uuid.uuid4())[:8].upper(),
            trace_id=trace_id,
            operation=operation,
            service=self._service,
            parent_id=parent_id,
        )

        with self._lock:
            self._remember(trace_id).add_span(span)

        return SpanContext(span)

    def get_trace(self, trace_id: str) -> Optional[Trace]:
        return self._traces.get(trace_id)

    def all_traces(self) -> list[Trace]:
        return list(self._traces.values())

    def recent_traces(self, n: int = 10) -> list[Trace]:
        traces = sorted(self._traces.values(), key=lambda t: t.created_at, reverse=True)
        return traces[:n]

    def error_traces(self) -> list[Trace]:
        return [t for t in self._traces.values() if t.has_errors]

    def trace_count(self) -> int:
        return len(self._traces)

    def clear(self) -> None:
        with self._lock:
            self._traces.clear()


class SpanContext:
    """Context manager wrapper for Span."""

    def __init__(self, span: Span) -> None:
        self._span  = span
        self._token = None

    def __enter__(self) -> Span:
        self._token = _active_span.set(self._span)
        return self._span

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if exc_type is not None:
            self._span.set_error(str(exc_val))
        self._span.finish()
        _active_span.reset(self._token)
        return False   # don't suppress exceptions
