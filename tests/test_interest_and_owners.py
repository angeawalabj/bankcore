"""
Tests — interest is paid once a year, and two people may share a name
"""

from datetime import datetime

import pytest

from bankcore.application.commands import ApplyInterestCommand, CreateAccountCommand
from bankcore.application.cqrs import cqrs
from bankcore.application.use_cases import AccountRegistry, BankApplicationService
from bankcore.container import BankContainer
from bankcore.infrastructure.persistence.in_memory_repository import InMemoryAccountRepository
from bankcore.infrastructure.persistence.schema import get_connection
from bankcore.infrastructure.persistence.sqlite_repository import SQLiteAccountRepository
from bankcore.presentation.api_handler import BankAPIHandler
from bankcore.presentation.scheduler import InterestScheduler
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceRequest


@pytest.fixture(params=[
    AccountRegistry, InMemoryAccountRepository, lambda: SQLiteAccountRepository(get_connection()),
], ids=["registry", "memory", "sqlite"])
def repository(request):
    return request.param()


@pytest.fixture
def bank(repository):
    return BankApplicationService(BankContainer.build_for_testing(), registry=repository)


def open_account(bank, name="Alice Martin", kind="savings", owner_id=None):
    return bank.create_account(
        CreateAccountCommand(name, kind, 1_000.0, "test", owner_id=owner_id))


class TestInterest:

    def test_paid_once_a_year(self, bank):
        account = open_account(bank).data["account_id"]
        when    = datetime(2026, 1, 1)
        assert bank.apply_interest(ApplyInterestCommand(account, "x", when)).success
        again = bank.apply_interest(ApplyInterestCommand(account, "x", datetime(2026, 12, 31)))
        assert again.error_code == "INTEREST_ALREADY_PAID"
        assert bank.get_account(account)["balance"] == 1_025.0

    def test_paid_again_the_next_year(self, bank):
        account = open_account(bank).data["account_id"]
        for year in (2026, 2027):
            assert bank.apply_interest(
                ApplyInterestCommand(account, "x", datetime(year, 1, 1))).success
        assert bank.get_account(account)["balance"] == pytest.approx(1_050.625)

    def test_scheduler_can_be_restarted(self, tmp_path):
        """Even after the program stopped: the memory is in the database."""
        path = str(tmp_path / "bank.db")
        credited = []
        for run in range(2):
            repository = SQLiteAccountRepository(get_connection(path))
            bank = BankApplicationService(BankContainer.build_for_testing(), registry=repository)
            if run == 0:
                open_account(bank)
            scheduler = InterestScheduler(bank, repository)
            expected  = scheduler.preview()["total_to_credit"]
            report    = scheduler.run()
            assert report.total_credited == expected
            credited.append((report.accounts_processed, report.accounts_skipped, expected))
        assert credited == [(1, 0, 25.0), (0, 1, 0)]

    def test_event_sourced_side_too(self):
        facade = cqrs.CQRSFacade()
        facade.handle_command(cqrs.OpenAccountCommand(
            account_id="B1", owner_name="Bob", account_type="savings", initial_deposit=1_000.0))
        assert facade.handle_command(cqrs.ApplyInterestCommand(account_id="B1")).success
        assert not facade.handle_command(cqrs.ApplyInterestCommand(account_id="B1")).success


class TestNamesakes:

    def test_two_people_may_share_a_name(self, bank, repository):
        first, second = (open_account(bank).data for _ in range(2))
        assert first["owner_id"] != second["owner_id"]
        assert len(repository.find_by_owner("Alice Martin")) == 2
        assert [a.account_id for a in repository.find_by_owner_id(first["owner_id"])] \
            == [first["account_id"]]

    def test_one_person_may_have_two_accounts(self, bank, repository):
        first  = open_account(bank).data
        second = open_account(bank, kind="current", owner_id=first["owner_id"])
        assert second.success
        assert len(repository.find_by_owner_id(first["owner_id"])) == 2
        assert repository.find_by_id(second.data["account_id"]).owner_id == first["owner_id"]

    def test_unknown_or_borrowed_customer_number_is_refused(self, bank):
        alice = open_account(bank).data
        assert open_account(bank, owner_id="NOBODY").error_code == "OWNER_NOT_FOUND"
        assert open_account(bank, "Bob", owner_id=alice["owner_id"]).error_code == "OWNER_MISMATCH"

    def test_the_api_accepts_a_customer_number(self, bank):
        api = BankAPIHandler(bank)
        body = {"owner_name": "Alice Martin", "initial_deposit": 500.0}
        first = api.create_account(body)
        again = api.create_account({**body, "owner_id": first.body["owner_id"]})
        assert (again.status_code, again.body["owner_id"]) == (201, first.body["owner_id"])
        assert api.create_account({**body, "owner_id": "NOBODY"}).status_code == 404
        assert api.create_account(
            {**body, "owner_name": "Bob", "owner_id": first.body["owner_id"]}).status_code == 409
        assert api.create_account({**body, "owner_id": ["x"]}).status_code == 422

    def test_sqlite_keeps_one_row_per_person(self):
        connection = get_connection()
        bank = BankApplicationService(
            BankContainer.build_for_testing(), registry=SQLiteAccountRepository(connection))
        first = open_account(bank).data
        open_account(bank, owner_id=first["owner_id"])
        open_account(bank)
        assert connection.execute("SELECT count(*) FROM owner").fetchone()[0] == 2

    def test_through_the_service(self):
        service = AccountService()
        body    = {"owner_name": "Alice", "account_type": "current", "initial_deposit": 100}
        first   = service.handle(ServiceRequest("POST", "/accounts", body)).body
        second  = service.handle(ServiceRequest(
            "POST", "/accounts", {**body, "owner_id": first["owner_id"]})).body
        assert second["owner_id"] == first["owner_id"]
