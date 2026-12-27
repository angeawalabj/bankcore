"""
BankCore — Day 27: RBAC (Role-Based Access Control)
=====================================================
Controls who can do what in BankCore.

Design:
  - Permission: atomic capability ("transfer", "deposit", "create_account")
  - Role: named set of permissions (Teller, Manager, Admin)
  - Principal: authenticated entity with a role
  - AuthorizationContext: injected into Use Cases (DIP J10)
  - @requires_permission: decorator for Use Case methods

Roles hierarchy:
  Teller  → deposit, withdraw (5000 at a time), view_account
  Manager → Teller + transfer (50000 at a time), close_account, view_reports
  Admin   → Manager + create_account, manage_users, configure_system

Connection to previous days:
  - J10 (DIP): AuthorizationContext is a Protocol — injectable, testable
  - J11 (Use Cases): permission check wraps Use Case execution
  - J26 (Audit Log): every authorization decision is logged
"""

from __future__ import annotations
import inspect
import threading
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import date
from enum import Enum
from functools import wraps
from types import MappingProxyType
from typing import Any, Callable, Mapping, Optional

from bankcore.domain.amounts import is_positive_amount


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------

class Permission(str, Enum):
    # Account operations
    VIEW_ACCOUNT    = "view_account"
    DEPOSIT         = "deposit"
    WITHDRAW        = "withdraw"
    TRANSFER        = "transfer"
    CLOSE_ACCOUNT   = "close_account"
    CREATE_ACCOUNT  = "create_account"

    # Administrative
    VIEW_REPORTS    = "view_reports"
    MANAGE_USERS    = "manage_users"
    CONFIGURE       = "configure_system"
    VIEW_AUDIT_LOG  = "view_audit_log"


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

class Role(Enum):
    TELLER  = "teller"
    MANAGER = "manager"
    ADMIN   = "admin"
    SYSTEM  = "system"   # internal service calls


# Role → Permission mapping. Read-only: nobody grants a right by accident.
ROLE_PERMISSIONS: Mapping[Role, frozenset[Permission]] = MappingProxyType({
    Role.TELLER: frozenset({
        Permission.VIEW_ACCOUNT,
        Permission.DEPOSIT,
        Permission.WITHDRAW,
    }),
    Role.MANAGER: frozenset({
        Permission.VIEW_ACCOUNT,
        Permission.DEPOSIT,
        Permission.WITHDRAW,
        Permission.TRANSFER,
        Permission.CLOSE_ACCOUNT,
        Permission.VIEW_REPORTS,
        Permission.VIEW_AUDIT_LOG,
    }),
    Role.ADMIN: frozenset({
        Permission.VIEW_ACCOUNT,
        Permission.DEPOSIT,
        Permission.WITHDRAW,
        Permission.TRANSFER,
        Permission.CLOSE_ACCOUNT,
        Permission.CREATE_ACCOUNT,
        Permission.VIEW_REPORTS,
        Permission.VIEW_AUDIT_LOG,
        Permission.MANAGE_USERS,
        Permission.CONFIGURE,
    }),
    Role.SYSTEM: frozenset(Permission),   # system has all permissions
})


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Principal:
    """
    An authenticated entity requesting an operation.
    Immutable: neither identity nor limits can change mid-request.

    limits:       highest amount for one operation, e.g. {"transfer": 5000.0}
    daily_limits: highest total over one day
    """
    user_id:   str
    username:  str
    role:      Role
    limits:       Mapping[str, float] = field(default_factory=dict)
    daily_limits: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("limits", "daily_limits"):
            object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))

    def has_permission(self, permission: Permission) -> bool:
        return permission in ROLE_PERMISSIONS.get(self.role, frozenset())

    def get_limit(self, operation: str, default: float = float("inf")) -> float:
        return self.limits.get(operation, default)

    def __str__(self) -> str:
        return f"{self.username}({self.role.value})"


# Convenience factory functions
DAILY_FACTOR = 4   # over a day: four operations at the highest amount

def _limited(limit: float) -> dict:
    return {
        "limits":       {"transfer": limit, "withdraw": limit},
        "daily_limits": {"transfer": limit * DAILY_FACTOR, "withdraw": limit * DAILY_FACTOR},
    }

def teller(user_id: str, username: str, transfer_limit: float = 5_000.0) -> Principal:
    return Principal(user_id, username, Role.TELLER, **_limited(transfer_limit))

def manager(user_id: str, username: str, transfer_limit: float = 50_000.0) -> Principal:
    return Principal(user_id, username, Role.MANAGER, **_limited(transfer_limit))

def admin(user_id: str, username: str) -> Principal:
    return Principal(user_id, username, Role.ADMIN)

def system_principal() -> Principal:
    return Principal("system", "system", Role.SYSTEM)


# ---------------------------------------------------------------------------
# Authorization exceptions
# ---------------------------------------------------------------------------

class AuthorizationError(Exception):
    """Raised when a principal lacks a required permission."""

    def __init__(self, principal: Principal, permission: Permission) -> None:
        self.principal  = principal
        self.permission = permission
        super().__init__(
            f"Principal '{principal}' does not have permission '{permission.value}'."
        )


class LimitExceededError(Exception):
    """Raised when an operation exceeds the principal's allowed limit."""

    def __init__(self, principal: Principal, operation: str,
                 amount: float, limit: float, period: str = "") -> None:
        self.principal = principal
        self.operation = operation
        self.amount    = amount
        self.limit     = limit
        super().__init__(
            f"Principal '{principal}' {period}limit exceeded for '{operation}': "
            f"{amount:.2f} > {limit:.2f}."
        )


# ---------------------------------------------------------------------------
# AuthorizationService
# ---------------------------------------------------------------------------

class AuthorizationService:
    """
    Checks permissions and limits for a principal.

    Used by Use Cases (J11) to guard operations before execution.
    Injected via constructor (DIP J10) — testable with fake principals.

    Daily totals live in memory: a restart forgets them.
    """

    MAX_DECISIONS = 1000   # kept in memory; the audit log keeps them all

    def __init__(self, audit_log=None, today: Callable[[], date] = date.today) -> None:
        self._audit     = audit_log
        self._today     = today
        self._lock      = threading.Lock()
        self._used:     dict[tuple[str, str], tuple[date, float]] = {}
        self._decisions = deque(maxlen=self.MAX_DECISIONS)
        self._denied    = 0

    def authorize(
        self,
        principal: Principal,
        permission: Permission,
        resource: str = "",
        amount: Optional[float] = None,
    ) -> None:
        """
        Authorize an operation. Raises on failure.
        Records the decision in the audit log (J26) — BEFORE the operation:
        if it cannot be written, the operation does not take place.

        A limit that cannot be checked is a refusal: when the principal has
        one for this operation, the amount is required.
        """
        operation = permission.value
        try:
            if not principal.has_permission(permission):
                raise AuthorizationError(principal, permission)
            if amount is None:
                if operation in principal.limits or operation in principal.daily_limits:
                    raise ValueError(f"'{operation}' has a limit: an amount is required.")
            else:
                self._check_amount(principal, operation, amount)
        except Exception as refusal:
            decision = "LIMIT_EXCEEDED" if isinstance(refusal, LimitExceededError) else "DENIED"
            self._record_decision(principal, permission, resource, decision, amount)
            raise

        try:
            self._record_decision(principal, permission, resource, "GRANTED", amount)
        except Exception:
            self.give_back(principal, permission, amount)
            raise

    def _check_amount(self, principal: Principal, operation: str, amount: float) -> None:
        if not is_positive_amount(amount):   # nan is never "greater than" a limit
            raise ValueError(f"Amount must be positive, got {amount}.")

        limit = principal.get_limit(operation)
        if amount > limit:
            raise LimitExceededError(principal, operation, amount, limit)

        daily = principal.daily_limits.get(operation)
        if daily is None:
            return
        key, today = (principal.user_id, operation), self._today()
        with self._lock:   # check and count together: two requests cannot both squeeze in
            day, used = self._used.get(key, (today, 0.0))
            total     = round((used if day == today else 0.0) + amount, 2)
            if total > daily:
                raise LimitExceededError(principal, operation, total, daily, "daily ")
            self._used[key] = (today, total)

    def give_back(self, principal: Principal, permission: Permission,
                  amount: Optional[float]) -> None:
        """An authorized operation that did not take place no longer counts today."""
        key = (principal.user_id, permission.value)
        with self._lock:
            if amount is not None and key in self._used:
                day, used = self._used[key]
                if day == self._today():
                    self._used[key] = (day, round(max(0.0, used - amount), 2))

    def can(self, principal: Principal, permission: Permission) -> bool:
        """
        Does the role allow it? For display only (hide a button): limits are
        not checked, and hiding a button protects nothing.
        """
        return principal.has_permission(permission)

    def _record_decision(
        self,
        principal: Principal,
        permission: Permission,
        resource: str,
        decision: str,
        amount: Optional[float],
    ) -> None:
        # Identifiers, never names: a signed entry can no longer be erased
        record = {
            "principal":  principal.user_id,
            "role":       principal.role.value,
            "permission": permission.value,
            "resource":   resource,
            "decision":   decision,
            "amount":     None if amount is None else str(amount),
        }
        with self._lock:
            self._decisions.append({**record, "amount": amount})
            self._denied += decision != "GRANTED"

        if self._audit is not None:
            self._audit.append(
                f"AUTHZ_{decision}",
                actor=principal.user_id,
                resource=resource or permission.value,
                payload=record,
            )

    def record_outcome(self, principal: Principal, permission: Permission,
                       resource: str, outcome: str, reason: str = "") -> None:
        """
        What became of an authorized operation: DONE, REFUSED or FAILED.
        Never raises: the money has already moved, or not.
        """
        if self._audit is None:
            return
        try:
            self._audit.append(
                f"OPERATION_{outcome}",
                actor=principal.user_id,
                resource=resource or permission.value,
                payload={"permission": permission.value, "reason": reason},
            )
        except Exception as error:
            print(f"[Authorization] ERROR: outcome not audited: {error}")

    @property
    def decisions(self) -> list[dict]:
        """The most recent decisions."""
        return list(self._decisions)

    def denied_count(self) -> int:
        """Every refusal: missing permission, exceeded limit, wrong amount."""
        return self._denied


# ---------------------------------------------------------------------------
# @requires_permission decorator
# ---------------------------------------------------------------------------

_MISSING = object()


def _find(arguments: dict, name: str) -> Any:
    """An argument called name, or else an argument that carries it (a command)."""
    if name in arguments:
        return arguments[name]
    for value in arguments.values():
        found = getattr(value, name, _MISSING)
        if found is not _MISSING:
            return found
    return _MISSING


def requires_permission(
    permission: Permission,
    amount_arg: Optional[str] = None,
    resource_arg: str = "account_id",
):
    """
    Decorator for Use Case methods that require authorization.

    Usage:
        class TransferUseCase:
            @requires_permission(Permission.TRANSFER, amount_arg="amount",
                                 resource_arg="from_account_id")
            def execute(self, command, principal: Principal):
                ...

    The amount and the resource are looked for by name, among the arguments
    then inside them (command.amount). An amount that cannot be found is an
    error, never a silent "no limit".

    The decorated method must receive a Principal.
    The AuthorizationService must be available as self._authz.
    """
    def decorator(func: Callable) -> Callable:
        signature = inspect.signature(func)

        @wraps(func)
        def wrapper(self, *args, **kwargs):
            bound     = signature.bind(self, *args, **kwargs)
            arguments = dict(list(bound.arguments.items())[1:])   # without self

            principal = next(
                (v for v in arguments.values() if isinstance(v, Principal)), None)
            if principal is None:
                raise ValueError(
                    f"@requires_permission: no Principal found for {func.__name__}"
                )

            amount = _find(arguments, amount_arg) if amount_arg else None
            if amount is _MISSING:
                raise ValueError(
                    f"@requires_permission: no '{amount_arg}' found for {func.__name__}"
                )
            resource = _find(arguments, resource_arg)

            authz = getattr(self, "_authz", None)
            if authz is None:
                raise ValueError(
                    f"@requires_permission: {self.__class__.__name__} "
                    f"has no _authz attribute"
                )
            authz.authorize(
                principal, permission,
                resource="" if resource is _MISSING else resource, amount=amount,
            )
            return func(self, *args, **kwargs)
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Secured Use Case wrapper
# ---------------------------------------------------------------------------

class SecuredBankApplicationService:
    """
    Wraps BankApplicationService with RBAC enforcement.

    Every operation requires an authenticated Principal.
    Authorization is checked before delegating to the inner service.
    The command is signed with the principal's identifier, whatever it said.
    The audit log receives the decision, then what became of the operation.

    Connection to J11 (Use Cases): wraps BankApplicationService
    Connection to J10 (DIP): AuthorizationService injected
    Connection to J26 (Audit): every decision logged
    """

    def __init__(self, app_service, authz: AuthorizationService) -> None:
        self._app   = app_service
        self._authz = authz

    def deposit(self, command, principal: Principal):
        return self._execute(self._app.deposit, command, principal,
                             Permission.DEPOSIT, command.account_id, command.amount)

    def withdraw(self, command, principal: Principal):
        return self._execute(self._app.withdraw, command, principal,
                             Permission.WITHDRAW, command.account_id, command.amount)

    def transfer(self, command, principal: Principal):
        return self._execute(self._app.transfer, command, principal,
                             Permission.TRANSFER, command.from_account_id, command.amount)

    def create_account(self, command, principal: Principal):
        return self._execute(self._app.create_account, command, principal,
                             Permission.CREATE_ACCOUNT)

    def _execute(self, operation: Callable, command, principal: Principal,
                 permission: Permission, resource: str = "",
                 amount: Optional[float] = None):
        self._authz.authorize(principal, permission, resource=resource, amount=amount)
        try:
            result = operation(replace(command, initiated_by=principal.user_id))
        except Exception as error:
            # Did it take place? We do not know: today's total keeps it
            self._authz.record_outcome(
                principal, permission, resource, "FAILED", type(error).__name__)
            raise
        if result.success:
            self._authz.record_outcome(
                principal, permission, resource or result.data.get("account_id", ""), "DONE")
        else:
            self._authz.give_back(principal, permission, amount)
            self._authz.record_outcome(
                principal, permission, resource, "REFUSED", result.error_code or "")
        return result

    def get_account(self, account_id: str, principal: Principal):
        self._authz.authorize(
            principal, Permission.VIEW_ACCOUNT,
            resource=account_id,
        )
        return self._app.get_account(account_id)

    def list_accounts(self, principal: Principal):
        self._authz.authorize(principal, Permission.VIEW_REPORTS)
        return self._app.list_accounts()
