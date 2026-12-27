#!/bin/sh
# AccountService — Docker entrypoint

set -e

echo "[entrypoint] Starting AccountService..."
echo "[entrypoint] Environment: ${BANKCORE_ENVIRONMENT:-development}"
echo "[entrypoint] Port: ${SERVICE_PORT:-8001}"

# "exec" replaces this shell with Python. Python then receives the stop
# signal directly, and Docker waits for it to finish.
exec python server.py
