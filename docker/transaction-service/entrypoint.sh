#!/bin/sh
# TransactionService — Docker entrypoint

set -e

echo "[entrypoint] Starting TransactionService..."
echo "[entrypoint] Environment: ${BANKCORE_ENVIRONMENT:-development}"
echo "[entrypoint] Port: ${SERVICE_PORT:-8002}"
echo "[entrypoint] AccountService URL: ${ACCOUNT_SERVICE_URL:-http://account-service:8001}"

# Stop at once if asked to while still waiting
trap 'exit 143' TERM INT

# Wait for AccountService to be ready (max 30 attempts)
# An error makes Python exit with 1, an answer lets it end with 0.
echo "[entrypoint] Waiting for AccountService..."
RETRIES=0
MAX_RETRIES=30
until python -c "
import urllib.request
urllib.request.urlopen('${ACCOUNT_SERVICE_URL:-http://account-service:8001}/health', timeout=2)
" 2>/dev/null; do
    RETRIES=$((RETRIES + 1))
    if [ $RETRIES -ge $MAX_RETRIES ]; then
        echo "[entrypoint] AccountService not ready after ${MAX_RETRIES} attempts — aborting."
        exit 1
    fi
    echo "[entrypoint] AccountService not ready yet (attempt $RETRIES/$MAX_RETRIES)..."
    sleep 1
done

echo "[entrypoint] AccountService is ready. Starting TransactionService."

# "exec" replaces this shell with Python. Python then receives the stop
# signal directly, and Docker waits for it to finish.
exec python server.py
