"""
BankCore — Day 19: AccountService HTTP Server
===============================================
Minimal HTTP server wrapping AccountService for Docker deployment.

Uses Python's built-in http.server — no external web framework.
In production (Day 20+) this would be replaced by FastAPI + uvicorn,
but for Day 19 the goal is containerisation, not web framework selection.

Routes:
  GET  /health              → liveness probe for Docker HEALTHCHECK
  GET  /metrics             → counters and latencies (Day 20)
  GET  /ready               → readiness probe (DB connection verified)
  GET  /accounts            → list accounts
  GET  /accounts/{id}       → get account by ID
  POST /accounts            → create account
  POST /accounts/{id}/movements → debit or credit an amount
  POST /accounts/{id}/reversals → undo a movement
"""

import json
import os
import sys
import signal
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlparse

# Add project root to path
sys.path.insert(0, "/app")

from bankcore.config_manager import ConfigManager
from bankcore.infrastructure.monitoring.tracer import TRACE_HEADER
from bankcore.infrastructure.persistence.schema import get_connection, path_from_url
from bankcore.infrastructure.persistence.sqlite_repository import SQLiteAccountRepository
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceRequest
from bankcore.infrastructure.monitoring.health_check import (
    HealthChecker, RepositoryHealthCheck,
)


# Global service instance
_config          = ConfigManager.get_instance()   # reads the BANKCORE_* variables
_database        = get_connection(path_from_url(_config.get("database.url")))
_account_service = AccountService(SQLiteAccountRepository(_database), _config)
_health_checker  = (
    HealthChecker("account-service")
    .add_check("database", RepositoryHealthCheck(_account_service.repository))
)
_server = None


class AccountServiceHandler(BaseHTTPRequestHandler):
    """HTTP request handler that delegates to AccountService."""

    def log_message(self, format, *args):
        """Override to use structured logging."""
        print(f"[AccountService] trace={getattr(self, '_trace_id', '-')} {format % args}")

    def do_GET(self):
        request = self._request()
        path    = request.path

        if path == "/health":
            self._respond(200, {"status": "ok", "service": "account-service"})
            return

        if path == "/ready":
            # Readiness (Day 20): composite HealthChecker, not an ad-hoc
            # inline check — same class exercised by test_monitoring.py.
            # report["status"] is "healthy"/"degraded"/"unhealthy"; the
            # HTTP status code is what Docker's healthcheck actually acts on.
            report = _health_checker.check()
            status_code = 200 if report.is_healthy else 503
            self._respond(status_code, report.to_dict())
            return

        # Delegate to AccountService router
        resp = _account_service.handle(request)
        self._respond(resp.status_code, resp.body, resp.headers)

    def do_POST(self):
        resp = _account_service.handle(self._request(self._read_body()))
        self._respond(resp.status_code, resp.body, resp.headers)

    def do_PATCH(self):
        resp = _account_service.handle(self._request(self._read_body()))
        self._respond(resp.status_code, resp.body, resp.headers)

    def do_DELETE(self):
        resp = _account_service.handle(self._request())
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
        raw = self.rfile.read(length)
        try:
            return json.loads(raw)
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
    """Graceful shutdown on SIGTERM (Docker stop)."""
    print("[AccountService] SIGTERM received — shutting down gracefully...")
    if _server:
        threading.Thread(target=_server.shutdown).start()


def main():
    global _server
    host = os.environ.get("SERVICE_HOST", "0.0.0.0")
    port = int(os.environ.get("SERVICE_PORT", "8001"))

    signal.signal(signal.SIGTERM, handle_sigterm)

    _server = HTTPServer((host, port), AccountServiceHandler)
    print(f"[AccountService] Listening on {host}:{port}")
    print(f"[AccountService] Environment: {os.environ.get('BANKCORE_ENVIRONMENT', 'unknown')}")

    try:
        _server.serve_forever()
    except KeyboardInterrupt:
        print("[AccountService] Keyboard interrupt — stopping.")
    finally:
        _server.server_close()
        _database.close()
        print("[AccountService] Server stopped.")


if __name__ == "__main__":
    main()
