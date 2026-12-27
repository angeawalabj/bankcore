"""
Tests — Day 27: RBAC
======================
Test strategy:
  1. Principal — role, permissions, limits
  2. Permission check — has_permission per role
  3. AuthorizationService — authorize, can, limits
  4. AuthorizationError and LimitExceededError
  5. SecuredBankApplicationService — wraps Use Cases with authz
  6. Audit log integration — decisions recorded
  7. Role hierarchy — Teller ⊂ Manager ⊂ Admin
"""

import sys
import pytest

sys.path.insert(0, "src")

from bankcore.config_manager import ConfigManager
from bankcore.alert_system import AlertSystem
from bankcore.account_type_registry import AccountTypeRegistry
from bankcore.account_factory import AccountFactory
from bankcore.protocols import FakeConfig, SpyAlertSystem
from bankcore.container import BankContainer
from bankcore.application.use_cases import BankApplicationService
from bankcore.infrastructure.persistence.in_memory_repository import InMemoryAccountRepository
from bankcore.application.commands import (
    CreateAccountCommand, DepositCommand, WithdrawCommand, TransferCommand,
)
from bankcore.application.rbac.rbac import (
    Permission, Role, Principal, ROLE_PERMISSIONS,
    AuthorizationService, AuthorizationError, LimitExceededError,
    SecuredBankApplicationService,
    teller, manager, admin, system_principal,
)
from bankcore.infrastructure.audit.audit_log import ImmutableAuditLog


@pytest.fixture(autouse=True)
def reset_state():
    ConfigManager._reset()
    AlertSystem._reset()
    AccountTypeRegistry._reset()
    AccountTypeRegistry._register_defaults()
    AccountFactory._reset_registry()
    yield
    ConfigManager._reset()
    AlertSystem._reset()
    AccountTypeRegistry._reset()
    AccountTypeRegistry._register_defaults()
    AccountFactory._reset_registry()


@pytest.fixture
def authz():
    return AuthorizationService()


@pytest.fixture
def app_service():
    container = BankContainer.build_for_testing()
    repo = InMemoryAccountRepository()
    return BankApplicationService(container, registry=repo)


@pytest.fixture
def secured(app_service, authz):
    return SecuredBankApplicationService(app_service, authz)


@pytest.fixture
def alice_id(secured):
    result = secured.create_account(
        CreateAccountCommand("Alice", "current", 2_000.0, "system"),
        principal=admin("admin-1", "admin"),
    )
    return result.data["account_id"]


@pytest.fixture
def bob_id(secured):
    result = secured.create_account(
        CreateAccountCommand("Bob", "savings", 1_000.0, "system"),
        principal=admin("admin-1", "admin"),
    )
    return result.data["account_id"]


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------

class TestPrincipal:

    def test_teller_has_deposit_permission(self):
        p = teller("T1", "john")
        assert p.has_permission(Permission.DEPOSIT) is True

    def test_teller_does_not_have_transfer(self):
        p = teller("T1", "john")
        assert p.has_permission(Permission.TRANSFER) is False

    def test_teller_does_not_have_create_account(self):
        p = teller("T1", "john")
        assert p.has_permission(Permission.CREATE_ACCOUNT) is False

    def test_manager_has_transfer(self):
        p = manager("M1", "jane")
        assert p.has_permission(Permission.TRANSFER) is True

    def test_manager_does_not_have_create_account(self):
        p = manager("M1", "jane")
        assert p.has_permission(Permission.CREATE_ACCOUNT) is False

    def test_admin_has_all_permissions(self):
        p = admin("A1", "boss")
        for permission in Permission:
            assert p.has_permission(permission) is True

    def test_system_has_all_permissions(self):
        p = system_principal()
        for permission in Permission:
            assert p.has_permission(permission) is True

    def test_principal_is_immutable(self):
        p = teller("T1", "john")
        with pytest.raises(Exception):
            p.role = Role.ADMIN

    def test_get_limit_default(self):
        p = teller("T1", "john", transfer_limit=5_000.0)
        # Key "transfer" is set by teller factory — returns configured limit
        assert p.get_limit("transfer") == 5_000.0
        # Unknown key returns default
        assert p.get_limit("unknown_op", default=1_000.0) == 1_000.0

    def test_get_limit_configured(self):
        p = teller("T1", "john", transfer_limit=5_000.0)
        assert p.get_limit("transfer") == 5_000.0

    def test_str_representation(self):
        p = teller("T1", "john")
        s = str(p)
        assert "john" in s
        assert "teller" in s


# ---------------------------------------------------------------------------
# Role hierarchy
# ---------------------------------------------------------------------------

class TestRoleHierarchy:

    def test_teller_permissions_subset_of_manager(self):
        teller_perms  = ROLE_PERMISSIONS[Role.TELLER]
        manager_perms = ROLE_PERMISSIONS[Role.MANAGER]
        assert teller_perms.issubset(manager_perms)

    def test_manager_permissions_subset_of_admin(self):
        manager_perms = ROLE_PERMISSIONS[Role.MANAGER]
        admin_perms   = ROLE_PERMISSIONS[Role.ADMIN]
        assert manager_perms.issubset(admin_perms)


# ---------------------------------------------------------------------------
# AuthorizationService
# ---------------------------------------------------------------------------

class TestAuthorizationService:

    def test_authorize_granted_for_valid_permission(self, authz):
        p = teller("T1", "john")
        authz.authorize(p, Permission.DEPOSIT, resource="ACC-001")
        assert authz.denied_count() == 0

    def test_authorize_raises_for_missing_permission(self, authz):
        p = teller("T1", "john")
        with pytest.raises(AuthorizationError) as exc_info:
            authz.authorize(p, Permission.TRANSFER, resource="ACC-001")
        assert "john" in str(exc_info.value)
        assert "transfer" in str(exc_info.value)

    def test_authorize_raises_limit_exceeded(self, authz):
        p = teller("T1", "john", transfer_limit=1_000.0)
        # Teller doesn't have TRANSFER, but test limit with WITHDRAW
        p2 = manager("M1", "jane", transfer_limit=500.0)
        with pytest.raises(LimitExceededError) as exc_info:
            authz.authorize(p2, Permission.TRANSFER, resource="ACC-001", amount=600.0)
        assert exc_info.value.amount == 600.0
        assert exc_info.value.limit  == 500.0

    def test_authorize_passes_within_limit(self, authz):
        p = manager("M1", "jane", transfer_limit=10_000.0)
        authz.authorize(p, Permission.TRANSFER, resource="ACC-001", amount=5_000.0)
        assert authz.denied_count() == 0

    def test_can_returns_bool_no_raise(self, authz):
        p = teller("T1", "john")
        assert authz.can(p, Permission.DEPOSIT)  is True
        assert authz.can(p, Permission.TRANSFER) is False

    def test_decisions_recorded(self, authz):
        p = teller("T1", "john")
        authz.authorize(p, Permission.DEPOSIT, resource="ACC-001")
        try:
            authz.authorize(p, Permission.TRANSFER, resource="ACC-001")
        except AuthorizationError:
            pass
        assert len(authz.decisions) == 2
        assert authz.decisions[0]["decision"] == "GRANTED"
        assert authz.decisions[1]["decision"] == "DENIED"

    def test_denied_count(self, authz):
        p = teller("T1", "john")
        for _ in range(3):
            try:
                authz.authorize(p, Permission.CREATE_ACCOUNT)
            except AuthorizationError:
                pass
        assert authz.denied_count() == 3

    def test_authorization_logged_to_audit_log(self):
        audit = ImmutableAuditLog(secret_key="test")
        authz = AuthorizationService(audit_log=audit)
        p     = teller("T1", "john")

        authz.authorize(p, Permission.DEPOSIT, resource="ACC-001")
        try:
            authz.authorize(p, Permission.TRANSFER, resource="ACC-001")
        except AuthorizationError:
            pass

        assert audit.count() == 2
        entries = audit.all_entries()
        assert entries[0].event_type == "AUTHZ_GRANTED"
        assert entries[1].event_type == "AUTHZ_DENIED"

        # Chain should be intact
        result = audit.verify_chain()
        assert result.is_valid is True


# ---------------------------------------------------------------------------
# SecuredBankApplicationService
# ---------------------------------------------------------------------------

class TestSecuredBankApplicationService:

    def test_admin_can_create_account(self, secured):
        result = secured.create_account(
            CreateAccountCommand("Carol", "current", 500.0, "admin"),
            principal=admin("A1", "boss"),
        )
        assert result.success is True

    def test_teller_cannot_create_account(self, secured):
        with pytest.raises(AuthorizationError):
            secured.create_account(
                CreateAccountCommand("Carol", "current", 500.0, "teller"),
                principal=teller("T1", "john"),
            )

    def test_teller_can_deposit(self, secured, alice_id):
        result = secured.deposit(
            DepositCommand(alice_id, 300.0, "teller"),
            principal=teller("T1", "john"),
        )
        assert result.success is True

    def test_teller_cannot_transfer(self, secured, alice_id, bob_id):
        with pytest.raises(AuthorizationError):
            secured.transfer(
                TransferCommand(alice_id, bob_id, 100.0, "teller"),
                principal=teller("T1", "john"),
            )

    def test_manager_can_transfer(self, secured, alice_id, bob_id):
        result = secured.transfer(
            TransferCommand(alice_id, bob_id, 500.0, "manager"),
            principal=manager("M1", "jane"),
        )
        assert result.success is True

    def test_manager_transfer_above_limit_fails(self, secured, alice_id, bob_id):
        m = manager("M1", "jane", transfer_limit=100.0)
        with pytest.raises(LimitExceededError):
            secured.transfer(
                TransferCommand(alice_id, bob_id, 500.0, "manager"),
                principal=m,
            )

    def test_teller_can_view_account(self, secured, alice_id):
        info = secured.get_account(alice_id, principal=teller("T1", "john"))
        assert info is not None
        assert info["owner_name"] == "Alice"

    def test_teller_cannot_list_all_accounts(self, secured):
        with pytest.raises(AuthorizationError):
            secured.list_accounts(principal=teller("T1", "john"))

    def test_manager_can_list_accounts(self, secured, alice_id):
        result = secured.list_accounts(principal=manager("M1", "jane"))
        assert isinstance(result, list)

    def test_system_principal_can_do_everything(self, secured, alice_id, bob_id):
        sys_p = system_principal()
        result = secured.transfer(
            TransferCommand(alice_id, bob_id, 1_000.0, "system"),
            principal=sys_p,
        )
        assert result.success is True

    def test_authz_decisions_tracked(self, secured, alice_id, bob_id, authz):
        count_before = len(authz.decisions)
        denied_before = authz.denied_count()

        secured.deposit(
            DepositCommand(alice_id, 100.0, "teller"),
            principal=teller("T1", "john"),
        )
        try:
            secured.transfer(
                TransferCommand(alice_id, bob_id, 100.0, "teller"),
                principal=teller("T1", "john"),
            )
        except AuthorizationError:
            pass

        assert len(authz.decisions) == count_before + 2
        assert authz.denied_count() == denied_before + 1


# ---------------------------------------------------------------------------
# What someone would really try
# ---------------------------------------------------------------------------

from datetime import date
from types import SimpleNamespace

from bankcore.application.rbac.rbac import requires_permission


class Guarded:
    def __init__(self, authz):
        self._authz = authz

    @requires_permission(Permission.TRANSFER, amount_arg="amount",
                         resource_arg="from_account_id")
    def execute(self, command, principal):
        return "done"

    @requires_permission(Permission.TRANSFER, amount_arg="amount")
    def positional(self, delay, amount, principal):
        return "done"


class TestDecorator:

    def test_reads_the_amount_inside_the_command(self, authz):
        order = SimpleNamespace(amount=1_000_000, from_account_id="A1")
        with pytest.raises(LimitExceededError):
            Guarded(authz).execute(order, principal=manager("M1", "jane"))
        assert authz.decisions[0]["resource"] == "A1"

    def test_does_not_take_the_first_number_for_the_amount(self, authz):
        with pytest.raises(LimitExceededError):
            Guarded(authz).positional(5, 1_000_000, manager("M1", "jane"))

    def test_missing_amount_is_an_error_not_a_pass(self, authz):
        with pytest.raises(ValueError):
            Guarded(authz).execute(SimpleNamespace(), manager("M1", "jane"))

    def test_lets_a_normal_operation_through(self, authz):
        order = SimpleNamespace(amount=10, from_account_id="A1")
        assert Guarded(authz).execute(order, manager("M1", "jane")) == "done"

    def test_needs_a_principal(self, authz):
        with pytest.raises(ValueError):
            Guarded(authz).execute(SimpleNamespace(amount=1), None)


class TestLimits:

    @pytest.mark.parametrize("amount", [float("nan"), float("inf"), -5, 0])
    def test_what_is_not_an_amount_is_refused(self, authz, amount):
        with pytest.raises(ValueError):
            authz.authorize(admin("A", "root"), Permission.WITHDRAW, amount=amount)
        assert authz.denied_count() == 1

    def test_manager_cannot_withdraw_without_limit(self, authz):
        with pytest.raises(LimitExceededError):
            authz.authorize(manager("M1", "jane"), Permission.WITHDRAW, amount=1_000_000)

    def test_forgotten_amount_is_refused(self, authz):
        with pytest.raises(ValueError):
            authz.authorize(teller("T1", "john"), Permission.WITHDRAW)

    def test_splitting_the_sum_stops_at_the_daily_limit(self, authz):
        bob = teller("T4", "bob")
        for _ in range(4):
            authz.authorize(bob, Permission.WITHDRAW, amount=5_000)
        with pytest.raises(LimitExceededError, match="daily"):
            authz.authorize(bob, Permission.WITHDRAW, amount=1)
        authz.authorize(teller("T5", "eve"), Permission.WITHDRAW, amount=5_000)

    def test_tomorrow_is_another_day(self):
        days  = [date(2026, 1, 1)]
        authz = AuthorizationService(today=lambda: days[-1])
        bob   = teller("T4", "bob", transfer_limit=100)
        for _ in range(4):
            authz.authorize(bob, Permission.WITHDRAW, amount=100)
        days.append(date(2026, 1, 2))
        authz.authorize(bob, Permission.WITHDRAW, amount=100)

    def test_rights_cannot_be_enlarged(self):
        bob = teller("T4", "bob")
        with pytest.raises(TypeError):
            bob.limits["withdraw"] = 1e9
        with pytest.raises(AttributeError):
            ROLE_PERMISSIONS[Role.TELLER].add(Permission.TRANSFER)
        with pytest.raises(TypeError):
            ROLE_PERMISSIONS[Role.TELLER] = set(Permission)


class TestWhoDidWhat:

    @pytest.fixture
    def audit(self):
        return ImmutableAuditLog("key")

    @pytest.fixture
    def bank(self, app_service, audit):
        return SecuredBankApplicationService(app_service, AuthorizationService(audit))

    @pytest.fixture
    def account(self, bank):
        return bank.create_account(
            CreateAccountCommand("Alice Martin", "current", 2_000.0, "?"),
            principal=admin("E0", "root")).data["account_id"]

    def test_the_badge_signs_not_the_command(self, bank, account, app_service):
        result = bank.withdraw(WithdrawCommand(account, 10.0, "carla"), teller("E4", "bob"))
        assert result.data["initiated_by"] == "E4"
        events = app_service._container.alert_system._published
        assert events[-1].metadata["actor"] == "E4"
        assert events[0].metadata["actor"] == "E0"

    def test_no_name_is_signed(self, bank, account, audit):
        bank.withdraw(WithdrawCommand(account, 10.0, "x"), teller("E4", "bob"))
        text = str([e.to_dict() for e in audit.all_entries()])
        assert not any(name in text for name in ("Alice", "bob", "root"))

    def test_the_outcome_follows_the_decision(self, bank, account, audit):
        bob = teller("E4", "bob")
        bank.withdraw(WithdrawCommand(account, 10.0, "x"), bob)
        bank.withdraw(WithdrawCommand(account, 4_500.0, "x"), bob)
        assert [e.event_type for e in audit.all_entries()[2:]] == [
            "AUTHZ_GRANTED", "OPERATION_DONE", "AUTHZ_GRANTED", "OPERATION_REFUSED"]

    def test_refused_operations_do_not_use_the_daily_limit(self, bank, account):
        bob = teller("E4", "bob")
        for _ in range(10):
            assert not bank.withdraw(WithdrawCommand(account, 4_500.0, "x"), bob).success
        assert bank.withdraw(WithdrawCommand(account, 10.0, "x"), bob).success

    def test_no_audit_no_operation(self, app_service, account):
        class FullDisk:
            def append(self, *args, **kwargs):
                raise OSError("disk full")

        bank   = SecuredBankApplicationService(app_service, AuthorizationService(FullDisk()))
        before = app_service.get_account(account)["balance"]
        with pytest.raises(OSError):
            bank.withdraw(WithdrawCommand(account, 10.0, "x"), teller("E4", "bob"))
        assert app_service.get_account(account)["balance"] == before
