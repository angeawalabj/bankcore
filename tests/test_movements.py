"""
Tests — Day 23: moving money when answers may get lost
========================================================
AccountService receives amounts, never balances. Each movement carries a
number, so it can be repeated or undone without knowing what happened.
"""

import itertools
import threading

import pytest

from bankcore.application.saga.saga import (
    DebitSourceStep, SagaOrchestrator, SagaStatus, SagaStep, StepResult,
    create_international_transfer_saga,
)
from bankcore.infrastructure.persistence.in_memory_repository import InMemoryAccountRepository
from bankcore.infrastructure.persistence.schema import get_connection
from bankcore.infrastructure.persistence.sqlite_repository import SQLiteAccountRepository
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceClient, ServiceRequest, ServiceResponse
from bankcore.services.transaction_service.service import TransactionMicroservice


@pytest.fixture(params=["memory", "sqlite"])
def service(request):
    if request.param == "memory":
        yield AccountService(InMemoryAccountRepository())
        return
    conn = get_connection()
    yield AccountService(SQLiteAccountRepository(conn))
    conn.close()


def post(service, path, **body):
    return service.handle(ServiceRequest("POST", path, body=body))


def open_account(service, owner, deposit):
    return post(service, "/accounts", owner_name=owner,
                initial_deposit=deposit).body["account_id"]


def balance(service, account_id):
    return service.handle(ServiceRequest("GET", f"/accounts/{account_id}")).body["balance"]


class TestMovements:

    @pytest.fixture
    def alice(self, service):
        return open_account(service, "Alice", 500.0)

    def move(self, service, account, amount, number="op-1"):
        return post(service, f"/accounts/{account}/movements", amount=amount, operation_id=number)

    def undo(self, service, account, number="op-1"):
        return post(service, f"/accounts/{account}/reversals", operation_id=number)

    def test_same_number_is_applied_once(self, service, alice):
        first, second = (self.move(service, alice, -100.0) for _ in range(2))
        assert (first.body["applied"], second.body["applied"]) == (True, False)
        assert balance(service, alice) == 400.0

    def test_same_number_for_another_movement_is_refused(self, service, alice):
        self.move(service, alice, -100.0)
        assert self.move(service, alice, -50.0).body["code"] == "OPERATION_MISMATCH"
        assert balance(service, alice) == 400.0

    def test_reversal_keeps_what_happened_since(self, service, alice):
        self.move(service, alice, -100.0)
        self.move(service, alice, 2_000.0, "salary")
        self.undo(service, alice)
        self.undo(service, alice)   # repeated: nothing more
        assert balance(service, alice) == 2_500.0

    def test_movement_cancelled_before_it_arrives_is_refused(self, service, alice):
        assert self.undo(service, alice).status_code == 200
        assert self.move(service, alice, -100.0).body["code"] == "OPERATION_CANCELLED"
        assert balance(service, alice) == 500.0

    def test_money_already_spent_cannot_be_taken_back(self, service, alice):
        self.move(service, alice, 100.0)
        self.move(service, alice, -600.0, "rent")
        assert self.undo(service, alice).body["code"] == "INSUFFICIENT_FUNDS"
        assert balance(service, alice) == 0.0

    def test_movements_appear_in_the_history(self, service, alice):
        self.move(service, alice, -100.0)
        self.undo(service, alice)
        history = service.repository.find_by_id(alice).get_transactions()
        assert [t["amount"] for t in history][-2:] == [-100.0, 100.0]
        assert history[-1]["balance_after"] == 500.0

    @pytest.mark.parametrize("body", [
        {"amount": 0, "operation_id": "x"}, {"amount": "abc", "operation_id": "x"},
        {"amount": float("nan"), "operation_id": "x"}, {"amount": 10.0},
        {"amount": 10.0, "operation_id": ""},
    ])
    def test_unreadable_movement_is_refused(self, service, alice, body):
        assert post(service, f"/accounts/{alice}/movements", **body).body["code"] == "VALIDATION_ERROR"
        assert balance(service, alice) == 500.0

    def test_failed_write_changes_nothing(self, service, alice, monkeypatch):
        def full(*_):
            raise OSError("disk full")
        monkeypatch.setattr(service.repository, "save_with_operation", full)
        with pytest.raises(OSError):
            self.move(service, alice, -100.0)
        assert balance(service, alice) == 500.0


def test_simultaneous_debits_never_overdraw():
    service = AccountService()
    alice = open_account(service, "Alice", 100.0)
    barrier, codes = threading.Barrier(8), []

    def debit(n):
        barrier.wait()
        codes.append(post(service, f"/accounts/{alice}/movements",
                          amount=-80.0, operation_id=f"op-{n}").status_code)

    threads = [threading.Thread(target=debit, args=(n,)) for n in range(8)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert sorted(codes) == [200] + [422] * 7
    assert balance(service, alice) == 20.0


# ---------------------------------------------------------------------------
# Whatever gets lost on the way, the money adds up
# ---------------------------------------------------------------------------

class Unreliable:
    """Loses chosen POSTs to movements/reversals, before or after they act."""

    def __init__(self, service, lost: dict[int, str]):
        self._service, self._lost = service, lost
        self._count = itertools.count()

    def handle(self, request):
        if request.method != "POST" or request.path == "/accounts":
            return self._service.handle(request)
        when = self._lost.get(next(self._count))
        if when == "before":
            raise TimeoutError("no answer")
        response = self._service.handle(request)
        if when == "after":
            return ServiceResponse(503, {"error": "no answer"})
        return response


LOSSES = [
    dict(zip(range(start, start + length), [when] * length))
    for start in range(5) for length in (1, 3) for when in ("before", "after")
]


class TestMoneyAddsUp:

    @pytest.fixture
    def bank(self):
        service = AccountService()
        return service, open_account(service, "Alice", 500.0), open_account(service, "Bob", 200.0)

    def check(self, service, alice, bob, success):
        expected = (400.0, 300.0) if success else (500.0, 200.0)
        assert (balance(service, alice), balance(service, bob)) == expected

    @pytest.mark.parametrize("lost", LOSSES, ids=str)
    def test_transfer(self, bank, lost):
        service, alice, bob = bank
        client = ServiceClient("account-service", Unreliable(service, lost).handle)
        response = post(TransactionMicroservice(client), "/transfers",
                        from_account_id=alice, to_account_id=bob, amount=100.0)
        self.check(service, alice, bob, response.ok)

    @pytest.mark.parametrize("lost", LOSSES, ids=str)
    def test_saga(self, bank, lost):
        service, alice, bob = bank
        result = create_international_transfer_saga(Unreliable(service, lost)).execute({
            "from_account_id": alice, "to_account_id": bob, "amount": 100.0})
        assert result.status is not SagaStatus.FAILED
        self.check(service, alice, bob, result.success)

    def test_service_gone_for_good_calls_for_a_human(self, bank):
        service, alice, bob = bank
        gone = Unreliable(service, dict.fromkeys(range(1, 100), "after"))   # after the debit
        client = ServiceClient("account-service", gone.handle)
        response = post(TransactionMicroservice(client), "/transfers",
                        from_account_id=alice, to_account_id=bob, amount=100.0)
        assert (response.status_code, response.body["code"]) == (503, "NEEDS_ATTENTION")


class TestSagaRules:

    @pytest.fixture
    def service(self):
        return AccountService()

    def run(self, service, source, target, amount):
        return create_international_transfer_saga(service).execute(
            {"from_account_id": source, "to_account_id": target, "amount": amount})

    def test_same_refusals_as_everywhere_else(self, service):
        alice, bob = open_account(service, "Alice", 50_000.0), open_account(service, "Bob", 500.0)
        for amount in (-300.0, 0, float("nan"), "abc", 20_000.0):   # limit: 10 000
            assert not self.run(service, alice, bob, amount).success
        assert not self.run(service, alice, alice, 100.0).success
        assert (balance(service, alice), balance(service, bob)) == (50_000.0, 500.0)

    def test_salary_received_meanwhile_is_kept(self, service):
        alice = open_account(service, "Alice", 500.0)

        class SalaryThenFailure(SagaStep):
            name = "Convert"

            def execute(self, context):
                post(service, f"/accounts/{alice}/movements", amount=2_000.0, operation_id="salary")
                return StepResult.fail(self.name, "no rate")

            def compensate(self, context):
                return StepResult.ok(self.name)

        saga = SagaOrchestrator("t").add_step(DebitSourceStep(service)).add_step(SalaryThenFailure())
        result = saga.execute({"from_account_id": alice, "amount": 100.0})
        assert result.status is SagaStatus.COMPENSATED
        assert balance(service, alice) == 2_500.0

    def test_a_saga_runs_once(self, service):
        alice, bob = open_account(service, "Alice", 500.0), open_account(service, "Bob", 0.0)
        saga = create_international_transfer_saga(service)
        context = {"from_account_id": alice, "to_account_id": bob, "amount": 100.0}
        assert saga.execute(context).success
        with pytest.raises(RuntimeError, match="already run"):
            saga.execute(context)
        assert balance(service, alice) == 400.0
