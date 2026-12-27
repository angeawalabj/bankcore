"""
BankCore — Day 19: TransactionService HTTP Server
===================================================
HTTP server wrapping TransactionMicroservice for Docker deployment.

Connects to AccountService via HTTP (real ServiceClient, not in-process).
Uses ACCOUNT_SERVICE_URL environment variable for service discovery.

Routes:
  GET  /health                → liveness probe
  GET  /metrics             → counters and latencies (Day 20)
  GET  /ready                 → readiness (AccountService reachable)
  POST /transfers             → execute transfer
  POST /deposits              → execute deposit
  POST /withdrawals           → execute withdrawal
  GET  /transactions          → list transactions
  GET  /transactions/{id}     → get transaction by ID
"""

import json
import os
import sys
import signal
import threading
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlencode, urlparse

sys.path.insert(0, "/app")

from bankcore.services.shared.service_client import (
    ServiceClient, ServiceRequest, ServiceResponse,
)
from bankcore.infrastructure.resilience.circuit_breaker import (
    CircuitBreakerClient, CircuitState,
)
from bankcore.services.transaction_service.service import TransactionMicroservice
from bankcore.config_manager import ConfigManager
from bankcore.infrastructure.monitoring.tracer import TRACE_HEADER


def make_http_handler(base_url: str) -> callable:
    """
    Create a ServiceClient handler that calls a real HTTP endpoint.
    This replaces the in-process handler from Day 16.
    Same interface — TransactionMicroservice doesn't know the difference.
    """
    def handler(req: ServiceRequest) -> ServiceResponse:
        url = f"{base_url}{req.path}"
        if req.params:
            url += "?" + urlencode(req.params)

        if req.method == "GET":
            http_req = urllib.request.Request(url, method="GET")
        else:
            body_bytes = json.dumps(req.body).encode("utf-8")
            http_req   = urllib.request.Request(
                url, data=body_bytes, method=req.method
            )
            http_req.add_header("Content-Type", "application/json")
        for name, value in req.headers.items():
            http_req.add_header(name, value)

        try:
            with urllib.request.urlopen(http_req, timeout=5) as response:
                body = json.loads(response.read().decode("utf-8"))
                return ServiceResponse(response.status, body)
        except urllib.error.HTTPError as e:
            body = json.loads(e.read().decode("utf-8"))
            return ServiceResponse(e.code, body)
        except (urllib.error.URLError, Exception) as e:
            return ServiceResponse(503, {"error": str(e), "code": "SERVICE_UNAVAILABLE"})

    return handler


# Global service instance
_account_service_url = os.environ.get("ACCOUNT_SERVICE_URL", "http://account-service:8001")
_account_handler     = make_http_handler(_account_service_url)
_account_client      = ServiceClient("account-service", _account_handler)
_protected_client    = CircuitBreakerClient(
    _account_client, failure_threshold=5, recovery_timeout=30.0,
    on_state_change=lambda state: _show_circuit(state),
)
_tx_service          = TransactionMicroservice(_protected_client, ConfigManager.get_instance())
_server              = None


def _show_circuit(state: CircuitState) -> None:
    """A circuit that trips must be seen: in the journal and in /metrics."""
    print(f"[TransactionService] circuit to account-service: {state.name}")
    _tx_service.observer.metrics.gauge("account_circuit_open").set(
        0 if state is CircuitState.CLOSED else 1
    )


class TransactionServiceHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        print(f"[TransactionService] trace={getattr(self, '_trace_id', '-')} {format % args}")

    def do_GET(self):
        request = self._request()
        path    = request.path

        if path == "/health":
            self._respond(200, {"status": "ok", "service": "transaction-service"})
            return

        if path == "/ready":
            # Check AccountService reachability
            resp = _account_client.get("/health")
            if resp.ok:
                self._respond(200, {
                    "status": "ready",
                    "dependencies": {"account-service": "up"},
                })
            else:
                self._respond(503, {
                    "status": "not ready",
                    "dependencies": {"account-service": "down"},
                })
            return

        resp = _tx_service.handle(request)
        self._respond(resp.status_code, resp.body, resp.headers)

    def do_POST(self):
        resp = _tx_service.handle(self._request(self._read_body()))
        self._respond(resp.status_code, resp.body, resp.headers)

    def _request(self, body: dict = None) -> ServiceRequest:
        """Translate the HTTP request, filters after the "?" included."""
        url = urlparse(self.path)
        return ServiceRequest(
            method=self.command,
            path=url.path.rstrip("/"),
            body=body or {},
            params=dict(parse_qsl(url.query)),
            headers=dict(self.headers.items()),
        )

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        try:
            return json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            return {}

    def _respond(self, status: int, body: dict, headers: dict = None) -> None:
        payload = json.dumps(body).encode("utf-8")
        headers = headers or {}
        self._trace_id = headers.get(TRACE_HEADER, "-")   # printed by log_message
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(payload))
        self.end_headers()
        self.wfile.write(payload)


def handle_sigterm(signum, frame):
    print("[TransactionService] SIGTERM received — shutting down...")
    if _server:
        threading.Thread(target=_server.shutdown).start()


def main():
    global _server
    host = os.environ.get("SERVICE_HOST", "0.0.0.0")
    port = int(os.environ.get("SERVICE_PORT", "8002"))

    signal.signal(signal.SIGTERM, handle_sigterm)

    _server = HTTPServer((host, port), TransactionServiceHandler)
    print(f"[TransactionService] Listening on {host}:{port}")
    print(f"[TransactionService] AccountService URL: {_account_service_url}")

    try:
        _server.serve_forever()
    except KeyboardInterrupt:
        print("[TransactionService] Stopping.")
    finally:
        _server.server_close()


if __name__ == "__main__":
    main()
