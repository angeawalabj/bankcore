# AccountService — Dockerfile
#
# The application only uses the standard library (ADR-001): there is nothing
# to install, so there is no build stage, no compiler and no pip.
#
# Build (from the project root):
#   docker build -t bankcore/account-service:latest -f docker/account-service/Dockerfile .

FROM python:3.12-slim

LABEL maintainer="BankCore Architecture Challenge"
LABEL service="account-service"
LABEL version="1.0.0"

# Show each print at once in "docker logs"; don't write .pyc files
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Security: run as non-root user
RUN addgroup --system bankcore && \
    adduser --system --ingroup bankcore --no-create-home bankcore

WORKDIR /app

# The volume mounted here inherits this owner
RUN mkdir -p /app/data && chown bankcore:bankcore /app/data

# Source code last: it changes most often
COPY docker/account-service/entrypoint.sh docker/account-service/server.py ./
COPY src/bankcore/ ./bankcore/

USER bankcore

# Defaults, overridable with docker run -e or compose
ENV BANKCORE_ENVIRONMENT=production
ENV BANKCORE_DATABASE_URL=sqlite:////app/data/accounts.db
ENV SERVICE_PORT=8001
ENV SERVICE_HOST=0.0.0.0

HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8001/health', timeout=3)"]

EXPOSE 8001

ENTRYPOINT ["sh", "./entrypoint.sh"]
