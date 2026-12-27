"""
BankCore — Day 20: what every service notes about its own requests
====================================================================
Both services wrap their router in a RequestObserver. For each request it:
  - continues the caller's trace (X-Trace-ID / X-Span-ID headers),
    or starts one, and returns the trace number to the caller
  - counts the request, times it, and counts our own breakdowns

A refusal (4xx: not enough money, unknown account) is the bank doing its
job. Only a breakdown (5xx or an exception) counts as a failure.

GET /metrics returns the numbers. It is not counted itself.
"""

from __future__ import annotations
import re
import time
from typing import Callable

from bankcore.infrastructure.monitoring.metrics import MetricsRegistry
from bankcore.infrastructure.monitoring.tracer import SPAN_HEADER, TRACE_HEADER, Tracer
from bankcore.services.shared.service_client import ServiceRequest, ServiceResponse

# Comes from outside: accept a plain identifier, nothing else
_IDENTIFIER = re.compile(r"[A-Za-z0-9-]{1,64}")


class RequestObserver:

    def __init__(self, service_name: str, metrics: MetricsRegistry = None) -> None:
        self.tracer  = Tracer(service_name)
        self.metrics = MetricsRegistry() if metrics is None else metrics

    def handle(
        self,
        request: ServiceRequest,
        route: Callable[[ServiceRequest], ServiceResponse],
    ) -> ServiceResponse:
        path = request.path.rstrip("/")
        if request.method.upper() == "GET" and path == "/metrics":
            return ServiceResponse(200, self.metrics.snapshot())

        trace_id  = self._identifier(request, TRACE_HEADER)
        parent_id = self._identifier(request, SPAN_HEADER) if trace_id else None
        started   = time.perf_counter()
        self.metrics.increment("requests_total")

        with self.tracer.start_span(
            f"{request.method.upper()} {path}", trace_id=trace_id, parent_id=parent_id
        ) as span:
            try:
                response = route(request)
            except Exception:
                self.metrics.increment("requests_failed_total")
                raise
            span.set_tag("http.status", response.status_code)
            if response.status_code >= 500:
                self.metrics.increment("requests_failed_total")
                span.set_error(f"HTTP {response.status_code}")

        self.metrics.observe("request_latency_ms", (time.perf_counter() - started) * 1000)
        response.headers[TRACE_HEADER] = span.trace_id
        return response

    @staticmethod
    def _identifier(request: ServiceRequest, header: str) -> str | None:
        # HTTP does not distinguish upper and lower case in header names
        value = next(
            (v for k, v in request.headers.items() if k.lower() == header.lower()), ""
        )
        return value if _IDENTIFIER.fullmatch(value) else None
