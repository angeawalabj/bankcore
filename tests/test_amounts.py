"""
Tests — Amounts that are not amounts
======================================
float("nan") compares False with everything: `nan <= 0` is False, so is
`nan > balance`. A check written as "refuse if amount <= 0" lets it in, and
one transfer is then enough to destroy both balances. Infinity slips through
in the same way. Every door must refuse them, and so must the accounts.
"""

import math
import sys

import pytest

sys.path.insert(0, "src")

from bankcore.account import CurrentAccount, ProAccount, SavingsAccount
from bankcore.account_factory import AccountFactory
from bankcore.application.commands import (
    CreateAccountCommand, DepositCommand, TransferCommand, WithdrawCommand,
)
from bankcore.application.use_cases import BankApplicationService
from bankcore.container import BankContainer
from bankcore.domain.value_objects import Money
from bankcore.presentation.api_handler import BankAPIHandler
from bankcore.protocols import FakeConfig, SpyAlertSystem
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceClient
from bankcore.services.transaction_service.service import TransactionMicroservice
from bankcore.transaction_decorators import ValidationDecorator
from bankcore.transaction_service import TransactionService

NOT_AMOUNTS = [math.nan, math.inf, -math.inf]


@pytest.mark.parametrize("amount", NOT_AMOUNTS)
class TestNotAnAmount:

    @pytest.mark.parametrize("account_class", [CurrentAccount, SavingsAccount, ProAccount])
    def test_accounts_refuse_it(self, account_class, amount):
        account = account_class("Alice", 500.0)
        assert account.deposit(amount) is False
        assert account.can_withdraw(amount) is False
        assert account.withdraw(amount) is False
        assert account.balance == 500.0
        with pytest.raises(ValueError):
            account_class("Bob", amount)

    def test_factory_refuses_it(self, amount):
        with pytest.raises(ValueError):
            AccountFactory.create("current", "Alice", amount)

    @pytest.mark.parametrize("build", [
        lambda a: TransferCommand("A", "B", a, "t"),
        lambda a: DepositCommand("A", a, "t"),
        lambda a: WithdrawCommand("A", a, "t"),
        lambda a: CreateAccountCommand("Alice", "current", a, "t"),
        lambda a: Money(a, "EUR"),
    ], ids=["transfer", "deposit", "withdraw", "create", "money"])
    def test_commands_and_money_refuse_it(self, build, amount):
        with pytest.raises(ValueError):
            build(amount)

    @pytest.mark.parametrize("validated", [False, True])
    def test_services_refuse_it(self, amount, validated):
        service = TransactionService(FakeConfig(), SpyAlertSystem())
        if validated:
            service = ValidationDecorator(service, FakeConfig())
        alice, bob = CurrentAccount("Alice", 500.0), CurrentAccount("Bob", 200.0)
        assert not service.deposit(alice, amount)["success"]
        assert not service.withdraw(alice, amount)["success"]
        assert not service.transfer(alice, bob, amount)["success"]
        assert (alice.balance, bob.balance) == (500.0, 200.0)

    def test_api_answers_422_and_moves_nothing(self, amount):
        api = BankAPIHandler(BankApplicationService(BankContainer.build_for_testing()))
        alice, bob = (
            api.create_account({"owner_name": n, "initial_deposit": 500}).body["account_id"]
            for n in ("Alice", "Bob")
        )
        body = {"amount": str(amount), "from_account_id": alice, "to_account_id": bob}
        for response in (api.transfer(body), api.deposit(alice, body), api.withdraw(alice, body),
                         api.create_account({"owner_name": "X", "initial_deposit": str(amount)})):
            assert response.status_code == 422
        assert api.get_account(alice).body["balance"] == 500.0
        assert api.get_account(bob).body["balance"] == 500.0

    def test_microservices_answer_422_and_move_nothing(self, amount):
        accounts = ServiceClient("account-service", AccountService().handle)
        bank = ServiceClient("transaction-service", TransactionMicroservice(accounts).handle)
        alice, bob = (
            accounts.post("/accounts", {"owner_name": n, "initial_deposit": 500}).body["account_id"]
            for n in ("Alice", "Bob")
        )
        body = {"amount": amount, "account_id": alice,
                "from_account_id": alice, "to_account_id": bob}
        for path in ("/transfers", "/deposits", "/withdrawals"):
            assert bank.post(path, body).status_code == 422
        response = accounts.post(
            f"/accounts/{alice}/movements", {"amount": amount, "operation_id": "op"})
        assert response.status_code == 422
        assert accounts.get(f"/accounts/{alice}").body["balance"] == 500.0
