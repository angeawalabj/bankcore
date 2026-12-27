# TransactionService — Dockerfile
#
# The application only uses the standard library (ADR-001): there is nothing
# to install, so there is no build stage, no compiler and no pip.
#
# Build (from the project root):
#   docker build -t bankcore/transaction-service:latest -f docker/transaction-service/Dockerfile .

FROM python:3.12-slim

LABEL maintainer="BankCore Architecture Challenge"
LABEL service="transaction-service"
LABEL version="1.0.0"

# Show each print at once in "docker logs"; don't write .pyc files
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Security: run as non-root user
RUN addgroup --system bankcore && \
    adduser --system --ingroup bankcore --no-create-home bankcore

WORKDIR /app

# Source code last: it changes most often
COPY docker/transaction-service/entrypoint.sh docker/transaction-service/server.py ./
COPY src/bankcore/ ./bankcore/

USER bankcore

# Defaults, overridable with docker run -e or compose
ENV BANKCORE_ENVIRONMENT=production
ENV ACCOUNT_SERVICE_URL=http://account-service:8001
ENV SERVICE_PORT=8002
ENV SERVICE_HOST=0.0.0.0

HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8002/health', timeout=3)"]

EXPOSE 8002

ENTRYPOINT ["sh", "./entrypoint.sh"]
