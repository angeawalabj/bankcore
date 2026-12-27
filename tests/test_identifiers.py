"""
Tests — ADR-005: account numbers are full UUIDs, and never overwrite each other
"""

import re
import sqlite3
import uuid
from unittest.mock import patch

import pytest

from bankcore.account_factory import AccountFactory
from bankcore.application.ports import DuplicateAccountError
from bankcore.application.unit_of_work import UnitOfWork
from bankcore.application.use_cases import AccountRegistry
from bankcore.domain.domain_events import AccountOpened
from bankcore.domain.identifiers import new_id
from bankcore.domain.value_objects import AccountId
from bankcore.infrastructure.messaging.message_bus import Message
from bankcore.infrastructure.persistence.in_memory_repository import InMemoryAccountRepository
from bankcore.infrastructure.persistence.sqlite_repository import SQLiteAccountRepository
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceRequest

SAME = uuid.UUID("12345678123456781234567812345678")


def sqlite_repository():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return SQLiteAccountRepository(conn)


@pytest.fixture(params=[AccountRegistry, InMemoryAccountRepository, sqlite_repository])
def repository(request):
    return request.param()


@pytest.fixture
def twins():
    """Two people, one number: the draw that must never happen."""
    with patch("uuid.uuid4", return_value=SAME):
        alice = AccountFactory.create("current", "Alice", 5_000.0)
    with patch("uuid.uuid4", return_value=SAME):
        bob = AccountFactory.create("current", "Bob", 10.0)
    return alice, bob


def test_numbers_are_complete():
    full = re.compile(r"[0-9A-F]{32}")
    account = AccountFactory.create("current", "Alice", 1.0)
    for number in (
        new_id(), account.account_id, str(AccountId.generate()),
        account._history.last().transaction_id,
        Message(topic="t", payload={}).message_id, AccountOpened(AccountId("A")).event_id,
    ):
        assert full.fullmatch(number), number


def test_second_account_does_not_replace_the_first(repository, twins):
    alice, bob = twins
    repository.add(alice)
    with pytest.raises(DuplicateAccountError):
        repository.add(bob)
    kept = repository.find_by_id(alice.account_id)
    assert (kept.owner_name, kept.balance, repository.count()) == ("Alice", 5_000.0, 1)


def test_existing_account_can_still_be_updated(repository, twins):
    alice, _ = twins
    repository.add(alice)
    alice.deposit(10)
    repository.save(alice)
    assert repository.find_by_id(alice.account_id).balance == 5_010.0


def test_old_short_numbers_remain_usable(repository, twins):
    alice, _ = twins
    alice.__dict__["account_id"] = "A1B2C3D4"
    repository.add(alice)
    assert repository.find_by_id("A1B2C3D4").owner_name == "Alice"


def test_unit_of_work_refuses_it_too(repository, twins):
    alice, bob = twins
    repository.add(alice)
    unit = UnitOfWork(repository)
    unit.register_new(bob)
    with pytest.raises(DuplicateAccountError):
        unit.commit()
    assert repository.find_by_id(alice.account_id).balance == 5_000.0


def test_service_refuses_and_keeps_the_first():
    service = AccountService()
    with patch("uuid.uuid4", return_value=SAME):
        answers = [
            service.handle(ServiceRequest("POST", "/accounts", {
                "owner_name": name, "account_type": "current", "initial_deposit": 100}))
            for name in ("Alice", "Bob")
        ]
    assert [a.status_code for a in answers] == [201, 422]
    assert answers[1].body["code"] == "DUPLICATE_ACCOUNT"
    accounts = service.handle(ServiceRequest("GET", "/accounts")).body["accounts"]
    assert [a["owner_name"] for a in accounts] == ["Alice"]
