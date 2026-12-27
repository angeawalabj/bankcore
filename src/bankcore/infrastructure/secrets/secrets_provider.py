"""
BankCore — Day 28: Secrets Management
========================================
Manages sensitive credentials outside of ConfigManager and source code.

Problem: API keys, HMAC secrets, DB passwords in config files or env vars
are visible in logs, process lists, and container images.

Solution: SecretsProvider Protocol — a typed abstraction for secret access.
  - EnvSecretsProvider: reads from environment variables
  - FileSecretsProvider: reads files, e.g. those Docker mounts in /run/secrets
  - FirstFoundSecretsProvider: asks several providers in turn
  - InMemorySecretsProvider: in-memory store for tests (zero env dependency)
  - RotatingSecretsProvider: supports secret rotation with versioning

Connection to previous days:
  - J01 (ConfigManager): ConfigManager handles non-sensitive config;
    SecretsProvider handles sensitive values only
  - J10 (DIP): SecretsProvider is a Protocol — injectable, testable
  - J26 (Audit Log): AuditLog HMAC key comes from SecretsProvider
  - J27 (RBAC): JWT signing key (future) would come from SecretsProvider
  - J19 (Docker): ENV vars are the production delivery mechanism

Security principles:
  - Never log secret values
  - Secrets are fetched lazily (not loaded at startup)
  - get() raises SecretNotFoundError rather than returning None
    (callers must handle missing secrets explicitly)
  - An empty value is not a secret
"""

from __future__ import annotations
import os
from abc import ABC, abstractmethod
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, Union


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class SecretNotFoundError(Exception):
    """Raised when a requested secret does not exist."""

    def __init__(self, key: str, provider: str = "") -> None:
        self.key      = key
        self.provider = provider
        super().__init__(
            f"Secret '{key}' not found"
            + (f" in {provider}" if provider else "") + "."
        )


class SecretAccessError(Exception):
    """Raised when a secret exists but cannot be used (empty, unreadable, ambiguous)."""


def _not_empty(key: str, value: str) -> str:
    if not value or not value.strip():
        raise ValueError(f"Secret '{key}' cannot be empty.")
    return value


# ---------------------------------------------------------------------------
# SecretsProvider Protocol
# ---------------------------------------------------------------------------

class SecretsProvider(ABC):
    """
    Abstract interface for secret retrieval.

    Implementations must never log secret values.
    get() raises SecretNotFoundError if the secret does not exist.
    """

    @abstractmethod
    def get(self, key: str) -> str:
        """Return the value of a secret. Raises SecretNotFoundError if absent."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if the secret exists (without revealing its value)."""

    def get_or_default(self, key: str, default: str) -> str:
        """
        Return the secret value, or default if not found.

        Never for a key or a password: a default written in the code is public.
        """
        try:
            return self.get(key)
        except SecretNotFoundError:
            return default

    def get_versions(self, key: str) -> dict[int, str]:
        """
        Every known version, {number: value}; the highest number signs.

        By default the key itself is version 1, and the next ones are stored
        beside it as "<key>.v2", "<key>.v3"...
        """
        versions = {1: self.get(key)}
        while self.exists(f"{key}.v{len(versions) + 1}"):
            number = len(versions) + 1
            versions[number] = self.get(f"{key}.v{number}")
        return versions


# ---------------------------------------------------------------------------
# Secret keys constants — single source of truth
# ---------------------------------------------------------------------------

class SecretKeys:
    """
    Centralized registry of secret key names.
    Prevents typos: use SecretKeys.AUDIT_HMAC_KEY, not "audit_hmac_key".
    """
    AUDIT_HMAC_KEY      = "bankcore.audit.hmac_key"
    DATABASE_PASSWORD   = "bankcore.db.password"
    RABBITMQ_PASSWORD   = "bankcore.rabbitmq.password"
    REDIS_PASSWORD      = "bankcore.redis.password"
    JWT_SIGNING_KEY     = "bankcore.auth.jwt_signing_key"
    API_ENCRYPTION_KEY  = "bankcore.api.encryption_key"


# ---------------------------------------------------------------------------
# InMemorySecretsProvider — for tests
# ---------------------------------------------------------------------------

class InMemorySecretsProvider(SecretsProvider):
    """
    In-memory secrets store for testing.

    Usage:
        provider = InMemorySecretsProvider({
            SecretKeys.AUDIT_HMAC_KEY: "test-hmac-secret",
            SecretKeys.JWT_SIGNING_KEY: "test-jwt-secret",
        })
        key = provider.get(SecretKeys.AUDIT_HMAC_KEY)
    """

    def __init__(self, secrets: dict[str, str] = None) -> None:
        self._secrets: dict[str, str] = {}
        self._access_log = deque(maxlen=1000)   # the most recent ones
        self._accesses   = Counter()
        for key, value in (secrets or {}).items():
            self.set(key, value)

    def get(self, key: str) -> str:
        self._accesses[key] += 1
        self._access_log.append({
            "key":       key,
            "found":     key in self._secrets,
            "timestamp": datetime.now().isoformat(),
        })
        if key not in self._secrets:
            raise SecretNotFoundError(key, "InMemorySecretsProvider")
        return self._secrets[key]

    def exists(self, key: str) -> bool:
        return key in self._secrets

    def set(self, key: str, value: str) -> None:
        """Test utility — add or update a secret."""
        self._secrets[key] = _not_empty(key, value)

    def delete(self, key: str) -> None:
        """Test utility — remove a secret."""
        self._secrets.pop(key, None)

    @property
    def access_log(self) -> list[dict]:
        """Returns access log WITHOUT secret values (keys only)."""
        return list(self._access_log)

    def access_count(self, key: str) -> int:
        return self._accesses[key]


# ---------------------------------------------------------------------------
# EnvSecretsProvider — for production
# ---------------------------------------------------------------------------

class EnvSecretsProvider(SecretsProvider):
    """
    Reads secrets from environment variables.

    Key mapping: "bankcore.audit.hmac_key" → "BANKCORE_AUDIT_HMAC_KEY"
    (dots and dashes become underscores, uppercased)

    Production usage:
        export BANKCORE_AUDIT_HMAC_KEY="$(vault kv get -field=value secret/bankcore/audit)"
        provider = EnvSecretsProvider()
        key = provider.get(SecretKeys.AUDIT_HMAC_KEY)

    Docker/Kubernetes: prefer FileSecretsProvider, since "docker inspect"
    shows environment variables.
    Never put actual secret values in Dockerfiles or compose files.
    """

    def __init__(self, prefix: str = "") -> None:
        self._prefix = prefix.upper()
        self._owners: dict[str, str] = {}   # variable → the key that reads it

    def _env_key(self, key: str) -> str:
        """Convert secret key to environment variable name."""
        normalized = key.upper().replace(".", "_").replace("-", "_")
        if self._prefix:
            return f"{self._prefix}_{normalized}"
        return normalized

    def _read(self, key: str) -> str:
        env_key = self._env_key(key)
        owner   = self._owners.setdefault(env_key, key)
        if owner != key:   # "a.b_c" and "a_b.c" both become A_B_C
            raise SecretAccessError(
                f"Secrets '{owner}' and '{key}' share the variable {env_key}: rename one."
            )
        return os.environ.get(env_key, "").strip()

    def get(self, key: str) -> str:
        value = self._read(key)
        if not value:   # absent or empty: the same oversight
            raise SecretNotFoundError(key, f"EnvSecretsProvider(env={self._env_key(key)})")
        return value

    def exists(self, key: str) -> bool:
        return bool(self._read(key))

    def env_key_for(self, key: str) -> str:
        """Return the environment variable name for a given secret key."""
        return self._env_key(key)


# ---------------------------------------------------------------------------
# FileSecretsProvider — one file per secret
# ---------------------------------------------------------------------------

class FileSecretsProvider(SecretsProvider):
    """
    Reads each secret from a file bearing its name.

    Docker mounts secrets this way: /run/secrets/bankcore.audit.hmac_key
    """

    def __init__(self, directory: Union[str, Path] = "/run/secrets") -> None:
        self._directory = Path(directory)

    def _path(self, key: str) -> Path:
        if not key or "/" in key or "\\" in key or key.startswith("."):
            raise SecretAccessError(f"'{key}' is not a valid secret name.")
        return self._directory / key

    def get(self, key: str) -> str:
        path = self._path(key)
        try:
            value = path.read_text(encoding="utf-8").strip()   # editors add a line break
        except FileNotFoundError:
            raise SecretNotFoundError(key, f"FileSecretsProvider({self._directory})") from None
        except (OSError, UnicodeDecodeError) as error:
            raise SecretAccessError(
                f"Secret '{key}' cannot be read: {type(error).__name__}.") from None
        if not value:   # someone meant to put a secret here
            raise SecretAccessError(f"The file of secret '{key}' is empty.")
        return value

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


class FirstFoundSecretsProvider(SecretsProvider):
    """
    Asks each provider in turn: files first, then the environment, for example.

    Only an absent secret moves on to the next one. An empty or unreadable
    file is an error: looking elsewhere would hide it.
    """

    def __init__(self, *providers: SecretsProvider) -> None:
        if not providers:
            raise ValueError("At least one provider is needed.")
        self._providers = providers

    def get(self, key: str) -> str:
        for provider in self._providers:
            try:
                return provider.get(key)
            except SecretNotFoundError:
                continue
        raise SecretNotFoundError(
            key, ", ".join(type(p).__name__ for p in self._providers))

    def exists(self, key: str) -> bool:
        return any(provider.exists(key) for provider in self._providers)


# ---------------------------------------------------------------------------
# RotatingSecretsProvider — supports versioned secret rotation
# ---------------------------------------------------------------------------

@dataclass
class SecretVersion:
    """A versioned secret value."""
    version:    int
    value:      str = field(repr=False)   # printing a version must not reveal it
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    is_active:  bool = True


class RotatingSecretsProvider(SecretsProvider):
    """
    Supports secret rotation with versioning.

    Rotation without downtime:
      1. Add new version (both old and new are active)
      2. Migrate all clients to new version
      3. Deactivate old version

    Used for HMAC key rotation in the Audit Log (J26):
      - Old entries remain verifiable with old key version
      - New entries use the current key version
    """

    def __init__(self) -> None:
        self._secrets: dict[str, list[SecretVersion]] = {}

    def add_version(self, key: str, value: str) -> int:
        """Add a new version of a secret. Returns the new version number."""
        _not_empty(key, value)
        versions = self._secrets.setdefault(key, [])
        version  = len(versions) + 1
        versions.append(SecretVersion(version=version, value=value))
        return version

    def get(self, key: str) -> str:
        """Return the latest active version."""
        versions = self._secrets.get(key, [])
        active   = [v for v in versions if v.is_active]
        if not active:
            raise SecretNotFoundError(key, "RotatingSecretsProvider")
        return active[-1].value   # latest active version

    def get_version(self, key: str, version: int) -> str:
        """Return a specific version (for verifying old signatures)."""
        versions = self._secrets.get(key, [])
        for v in versions:
            if v.version == version:
                return v.value
        raise SecretNotFoundError(f"{key}@v{version}", "RotatingSecretsProvider")

    def exists(self, key: str) -> bool:
        versions = self._secrets.get(key, [])
        return any(v.is_active for v in versions)

    def deactivate_version(self, key: str, version: int) -> None:
        """Mark an old version as inactive (after rotation completes)."""
        for v in self._secrets.get(key, []):
            if v.version == version:
                v.is_active = False
                return
        raise SecretNotFoundError(f"{key}@v{version}", "RotatingSecretsProvider")

    def get_versions(self, key: str) -> dict[int, str]:
        """
        All versions, retired ones included: they still verify old signatures.
        The newest must be active, since it is the one that signs.
        """
        if self.current_version_number(key) != len(self._secrets[key]):
            raise SecretAccessError(
                f"The newest version of '{key}' is retired: add another one.")
        return {v.version: v.value for v in self._secrets[key]}

    def current_version_number(self, key: str) -> int:
        """Return the current (latest active) version number."""
        versions = self._secrets.get(key, [])
        active   = [v for v in versions if v.is_active]
        if not active:
            raise SecretNotFoundError(key, "RotatingSecretsProvider")
        return active[-1].version

    def list_versions(self, key: str) -> list[dict]:
        """Return version metadata WITHOUT values."""
        return [
            {
                "version":    v.version,
                "is_active":  v.is_active,
                "created_at": v.created_at,
            }
            for v in self._secrets.get(key, [])
        ]


# ---------------------------------------------------------------------------
# SecretsBankContainer — extends BankContainer with secrets
# ---------------------------------------------------------------------------

class SecretsAwareMixin:
    """
    Mixin that adds SecretsProvider access to any service.

    Usage:
        class AuditLogFactory(SecretsAwareMixin):
            def create(self, provider: SecretsProvider):
                return self.create_audit_log(provider, path="audit.jsonl")
    """

    def get_secret(
        self,
        provider: SecretsProvider,
        key: str,
        default: Optional[str] = None,
    ) -> str:
        if default is not None:
            return provider.get_or_default(key, default)
        return provider.get(key)

    def create_audit_log(self, provider: SecretsProvider, path=None):
        """
        Factory: create an ImmutableAuditLog with HMAC keys from SecretsProvider.

        No key, no log: SecretNotFoundError. All versions are handed over, so
        that a rotation does not make older entries look forged.
        """
        from bankcore.infrastructure.audit.audit_log import ImmutableAuditLog
        return ImmutableAuditLog(provider.get_versions(SecretKeys.AUDIT_HMAC_KEY), path)
