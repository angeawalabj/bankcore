"""
BankCore — Day 26: Immutable Audit Log
=========================================
Cryptographically signed and chained audit log.

Each entry:
  1. Contains its own SHA-256 hash (integrity)
  2. Contains the hash of the previous entry (chaining)
  3. Is signed with HMAC-SHA256 (authenticity)

Tampering detection:
  - Modify any entry → its content no longer matches its hash
  - Remove or insert one → the next entry points to the wrong hash
  - Recompute everything → impossible to sign without the key
  - Cut the end → invisible from inside: compare with a checkpoint kept elsewhere

Connection to previous days:
  - J03 (AuditLogger): writes to ImmutableAuditLog instead of a simple list
  - J21 (EventStore): same append-only philosophy + cryptographic guarantee
  - J28 (Secrets): HMAC key will come from SecretsProvider

Production considerations:
  - The HMAC key must be stored outside the application (HSM, Vault)
  - checkpoint() should be handed regularly to someone else
  - One file belongs to one process at a time
"""

from __future__ import annotations
import copy
import hashlib
import hmac
import json
import os
import threading
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping, Optional, Union

from bankcore.domain.identifiers import new_id


class AuditLogCorruptedError(Exception):
    """The file cannot be read, or changed behind our back."""


# ---------------------------------------------------------------------------
# Payload: a private, read-only copy
# ---------------------------------------------------------------------------

class ReadOnlyDict(dict):
    """Reads like a dict, refuses to change. A copy of it is an ordinary dict."""

    def _refuse(self, *args, **kwargs):
        raise TypeError("An audit entry cannot be modified.")

    __setitem__ = __delitem__ = __ior__ = _refuse
    update = clear = pop = popitem = setdefault = _refuse

    def __reduce__(self):
        return dict, (dict(self),)


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return ReadOnlyDict({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return value


def _to_text(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (Decimal, uuid.UUID)):
        return str(value)
    raise TypeError(
        f"{type(value).__name__} cannot be written in the audit log: "
        "give text, numbers, lists or dicts."
    )


def _as_json(content: dict) -> str:
    return json.dumps(content, sort_keys=True, default=_to_text, allow_nan=False)


# ---------------------------------------------------------------------------
# AuditEntry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuditEntry:
    """
    One immutable entry in the audit log.

    frozen=True: once created, the entry cannot be modified.
    Any attempt raises FrozenInstanceError — immutability enforced by runtime.

    Fields:
      entry_id:    unique identifier
      timestamp:   ISO-8601 creation time
      event_type:  category (TRANSFER, DEPOSIT, LOGIN, etc.)
      actor:       who triggered the event (user_id, service name)
      resource:    what was affected (account_id, etc.)
      payload:     full event data
      prev_hash:   SHA-256 of the previous entry ("GENESIS" for first)
      entry_hash:  SHA-256 of this entry's canonical content
      signature:   HMAC-SHA256 of entry_hash (proves key possession)
      sequence:    position in the log (1-indexed)
      key_version: which key signed it (Day 28: keys are changed)
    """
    entry_id:   str
    timestamp:  str
    event_type: str
    actor:      str
    resource:   str
    payload:    dict
    prev_hash:  str
    entry_hash: str
    signature:  str
    sequence:   int
    key_version: int = 1

    def __post_init__(self) -> None:
        # frozen=True protects the fields, not the inside of a dict
        object.__setattr__(self, "payload", _freeze(self.payload))

    def compute_hash(self) -> str:
        """SHA-256 of what the entry says NOW, to compare with entry_hash."""
        content = self.to_dict()
        del content["entry_hash"], content["signature"]
        return hashlib.sha256(_as_json(content).encode()).hexdigest()

    def to_dict(self) -> dict:
        return {
            "entry_id":   self.entry_id,
            "sequence":   self.sequence,
            "timestamp":  self.timestamp,
            "event_type": self.event_type,
            "actor":      self.actor,
            "resource":   self.resource,
            "payload":    copy.deepcopy(self.payload),
            "prev_hash":  self.prev_hash,
            "entry_hash": self.entry_hash,
            "signature":  self.signature,
            "key_version": self.key_version,
        }


# ---------------------------------------------------------------------------
# ImmutableAuditLog
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AuditCheckpoint:
    """What a witness keeps, somewhere else: enough to pin the whole past."""
    entry_count: int
    head_hash:   str


class ImmutableAuditLog:
    """
    Cryptographically chained, HMAC-signed audit log.

    Append-only: entries cannot be deleted or modified through this class.
    Each entry is linked to the previous via prev_hash.
    Each entry is signed with a secret key.

    Args:
        secret_key: required — a default key would be public, hence useless.
                    Either one key, or all its versions {1: ..., 2: ...}: the
                    highest signs, the others only verify older entries.
        path:       optional file (one JSON entry per line), read again on
                    the next start. Without it, everything stays in memory.

    Verification:
      log.verify_chain()            → contents, links and signatures
      log.verify_chain(checkpoint)  → and nothing known by the witness is missing
      log.verify_entry(e)           → one entry's content and signature
    """

    GENESIS_HASH = "GENESIS_0000000000000000000000000000000000000000000000"

    def __init__(self, secret_key: Union[str, Mapping[int, str]],
                 path: Union[str, Path, None] = None) -> None:
        versions = secret_key if isinstance(secret_key, Mapping) else {1: secret_key}
        if not versions or not all(versions.values()):
            raise ValueError("The audit log needs a secret key.")
        self._keys        = {number: key.encode("utf-8") for number, key in versions.items()}
        self._key_version = max(self._keys)
        self._lock        = threading.Lock()
        self._path        = Path(path) if path else None
        self._size        = 0   # what we know the file to weigh
        self._entries:    list[AuditEntry] = self._load()

    # ------------------------------------------------------------------
    # File
    # ------------------------------------------------------------------

    def _load(self) -> list[AuditEntry]:
        """Read the file. It may have been falsified: ask verify_chain()."""
        if self._path is None or not self._path.exists():
            return []
        raw = self._path.read_bytes()
        if raw and not raw.endswith(b"\n"):
            raise AuditLogCorruptedError(f"{self._path}: the last line is incomplete.")
        entries = []
        for number, line in enumerate(raw.splitlines(), start=1):
            try:
                entries.append(AuditEntry(**json.loads(line)))
            except (ValueError, TypeError) as error:
                raise AuditLogCorruptedError(
                    f"{self._path}: line {number} is unreadable."
                ) from error
        self._size = len(raw)
        return entries

    def _write(self, entry: AuditEntry) -> None:
        """Add one line, really on disk when we return. All of it, or nothing."""
        if self._path is None:
            return
        with open(self._path, "ab") as file:
            start = file.seek(0, os.SEEK_END)
            if start != self._size:
                raise AuditLogCorruptedError(
                    f"{self._path} was changed by someone else since our last entry."
                )
            line = (_as_json(entry.to_dict()) + "\n").encode()
            try:
                file.write(line)
                file.flush()
                os.fsync(file.fileno())
            except OSError:
                file.truncate(start)
                raise
        self._size = start + len(line)

    # ------------------------------------------------------------------
    # Write (append-only)
    # ------------------------------------------------------------------

    def append(
        self,
        event_type: str,
        actor:      str,
        resource:   str,
        payload:    dict,
    ) -> AuditEntry:
        """
        Append a new entry to the audit log.
        Thread-safe: only one writer at a time.
        """
        payload = json.loads(_as_json(payload))   # our own copy, as it will be read again
        with self._lock:
            content = {
                "entry_id":   new_id(),
                "sequence":   len(self._entries) + 1,
                "timestamp":  datetime.now(timezone.utc).isoformat(),
                "event_type": event_type,
                "actor":      actor,
                "resource":   resource,
                "payload":    payload,
                "prev_hash":  self.head_hash,
                "key_version": self._key_version,
            }
            entry_hash = AuditEntry(**content, entry_hash="", signature="").compute_hash()
            entry = AuditEntry(
                **content, entry_hash=entry_hash, signature=self._sign(entry_hash, self._key_version),
            )
            self._write(entry)
            self._entries.append(entry)
            return entry

    def _sign(self, entry_hash: str, key_version: int) -> str:
        return hmac.new(self._keys[key_version], entry_hash.encode(), hashlib.sha256).hexdigest()

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_entry(self, sequence: int) -> Optional[AuditEntry]:
        """Return entry by sequence number (1-indexed)."""
        if 1 <= sequence <= len(self._entries):
            return self._entries[sequence - 1]
        return None

    def get_by_resource(self, resource: str) -> list[AuditEntry]:
        """Return all entries for a given resource (e.g. account_id)."""
        return [e for e in self._entries if e.resource == resource]

    def get_by_event_type(self, event_type: str) -> list[AuditEntry]:
        return [e for e in self._entries if e.event_type == event_type]

    def all_entries(self) -> list[AuditEntry]:
        return list(self._entries)

    def count(self) -> int:
        return len(self._entries)

    @property
    def head_hash(self) -> str:
        """Hash of the most recent entry (or GENESIS if empty)."""
        if self._entries:
            return self._entries[-1].entry_hash
        return self.GENESIS_HASH

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------

    def checkpoint(self) -> AuditCheckpoint:
        """To be kept by someone else, then given back to verify_chain()."""
        with self._lock:
            return AuditCheckpoint(len(self._entries), self.head_hash)

    def verify_entry(self, entry: AuditEntry) -> bool:
        """
        Verify that an entry says what was signed, with our key.
        Returns False if the entry was tampered with or the key is wrong.
        """
        return self._content_matches(entry) and self._signature_matches(entry)

    @staticmethod
    def _content_matches(entry: AuditEntry) -> bool:
        try:
            return hmac.compare_digest(entry.compute_hash(), entry.entry_hash)
        except (TypeError, ValueError):
            return False   # something that append() would never have written

    def _signature_matches(self, entry: AuditEntry) -> bool:
        try:
            return hmac.compare_digest(
                self._sign(entry.entry_hash, entry.key_version), entry.signature)
        except (KeyError, TypeError, AttributeError):   # KeyError: a key we never had
            return False

    def verify_chain(
        self, checkpoint: Optional[AuditCheckpoint] = None
    ) -> "ChainVerificationResult":
        """
        Verify the entire chain from genesis to head.

        Checks:
          1. Each entry's content matches its own hash
          2. Each entry's prev_hash matches the previous entry's entry_hash
          3. Each entry's signature is valid
          4. Once a key has been replaced, it signs nothing more
          5. With a checkpoint: the log still contains, unchanged, all that
             the witness saw. Without it, a cut end cannot be noticed.

        Returns ChainVerificationResult with list of violations (empty = intact).
        """
        with self._lock:
            entries = list(self._entries)
        violations = []

        def report(sequence: int, violation_type: str, detail: str) -> None:
            violations.append(ChainViolation(
                sequence, violation_type, f"Entry {sequence}: {detail}"))

        expected_prev, newest_key = self.GENESIS_HASH, 0
        for position, entry in enumerate(entries, start=1):
            if not self._content_matches(entry):
                report(position, "TAMPERED_CONTENT", "content does not match its hash.")
            if entry.prev_hash != expected_prev:
                report(position, "BROKEN_CHAIN", "does not follow the previous entry.")
            if not self._signature_matches(entry):
                report(position, "INVALID_SIGNATURE", "signature verification failed.")
            elif entry.key_version < newest_key:   # a stolen old key?
                report(position, "RETIRED_KEY", "signed with a key already replaced.")
            else:
                newest_key = entry.key_version
            expected_prev = entry.entry_hash

        if checkpoint and checkpoint.entry_count > 0:
            count = checkpoint.entry_count
            if len(entries) < count:
                report(len(entries) + 1, "MISSING_ENTRIES",
                       f"the witness saw {count} entries, {len(entries)} remain.")
            elif entries[count - 1].entry_hash != checkpoint.head_hash:
                report(count, "REWRITTEN_HISTORY", "not the one the witness saw.")

        return ChainVerificationResult(
            is_valid=len(violations) == 0,
            entry_count=len(entries),
            violations=violations,
            head_hash=entries[-1].entry_hash if entries else self.GENESIS_HASH,
        )


# ---------------------------------------------------------------------------
# Verification results
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ChainViolation:
    sequence:       int
    violation_type: str   # TAMPERED_CONTENT, BROKEN_CHAIN, INVALID_SIGNATURE,
                          # RETIRED_KEY, MISSING_ENTRIES or REWRITTEN_HISTORY
    detail:         str


@dataclass(frozen=True)
class ChainVerificationResult:
    is_valid:    bool
    entry_count: int
    violations:  list
    head_hash:   str

    def summary(self) -> str:
        if self.is_valid:
            return (
                f"Chain INTACT: {self.entry_count} entries verified. "
                f"Head: {self.head_hash[:16]}..."
            )
        return (
            f"Chain COMPROMISED: {len(self.violations)} violation(s) "
            f"in {self.entry_count} entries. "
            f"First violation at entry {self.violations[0].sequence}."
        )
