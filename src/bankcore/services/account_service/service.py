"""
BankCore — Day 16: AccountService (Microservice)
=================================================
Autonomous microservice responsible for account lifecycle.

Responsibilities:
  - Create, read, update, close accounts
  - Enforce account-level business rules (type, owner, initial deposit)
  - Maintain its own data store (no shared database)

NOT responsible for:
  - Transaction processing (TransactionService's job)
  - Fee calculation (TransactionService's job)
  - Fraud detection (future AlertService's job)

API surface (simulated HTTP):
  GET    /accounts          → list all accounts
  GET    /accounts/{id}     → get one account
  GET    /accounts/{id}/profile → who and what kind, never the balance (cacheable)
  POST   /accounts          → create account
  POST   /accounts/{id}/movements → debit or credit an amount
  POST   /accounts/{id}/reversals → undo a movement, if it ever happened
  DELETE /accounts/{id}     → close account

Microservices rule: AccountService has its own data store.
It does NOT import TransactionService. Communication is one-way:
TransactionService calls AccountService.
"""

from __future__ import annotations
import re
import threading
from typing import Optional

from bankcore.services.shared.observer import RequestObserver
from bankcore.services.shared.service_client import ServiceRequest, ServiceResponse
from bankcore.infrastructure.persistence.in_memory_repository import (
    InMemoryAccountRepository,
)
from bankcore.application.commands import CreateAccountCommand
from bankcore.application.use_cases import BankApplicationService
from bankcore.application.specifications import OwnerSpec, TypeSpec
from bankcore.domain.amounts import is_valid_balance
from bankcore.protocols import FakeConfig, SpyAlertSystem
from bankcore.container import BankContainer
from bankcore.transaction_history import TransactionHistory


class AccountService:
    """
    AccountService microservice.

    Exposes a handle(request) method that acts as the HTTP router.
    ServiceClient calls this method — in Day 19 it becomes a real
    FastAPI/Flask router.

    Owns:
        - Its own repository: in memory by default, SQLite in Docker (Day 19)
        - Its own BankContainer, with FakeConfig unless a config is given
        - No reference to TransactionService
    """

    SERVICE_NAME = "account-service"

    def __init__(self, repository=None, config=None) -> None:
        self.observer = RequestObserver(self.SERVICE_NAME)
        self._lock = threading.Lock()
        self._container = BankContainer.build(
            config=config or FakeConfig(),
            alert_system=SpyAlertSystem(),
        )
        self._repo = InMemoryAccountRepository() if repository is None else repository
        self._app  = BankApplicationService(self._container, registry=self._repo)

    # ------------------------------------------------------------------
    # HTTP-style router
    # ------------------------------------------------------------------

    def handle(self, request: ServiceRequest) -> ServiceResponse:
        """Answer a request, and note how it went (Day 20)."""
        return self.observer.handle(request, self._route)

    def _route(self, request: ServiceRequest) -> ServiceResponse:
        """Route incoming requests to the appropriate handler."""
        method = request.method.upper()
        path   = request.path.rstrip("/")

        # GET /accounts
        if method == "GET" and path == "/accounts":
            return self._list_accounts(request)

        # GET /accounts/{id}/profile
        if method == "GET" and path.startswith("/accounts/") and path.endswith("/profile"):
            account_id = path.split("/accounts/")[1].removesuffix("/profile")
            return self._get_profile(account_id)

        # GET /accounts/{id}
        if method == "GET" and re.fullmatch(r"/accounts/[^/]+", path):
            account_id = path.split("/accounts/")[1]
            return self._get_account(account_id)

        # POST /accounts
        if method == "POST" and path == "/accounts":
            with self._lock:
                return self._create_account(request)

        # POST /accounts/{id}/movements and /reversals
        match = re.fullmatch(r"/accounts/([^/]+)/(movements|reversals)", path)
        if method == "POST" and match:
            action = self._move if match.group(2) == "movements" else self._reverse
            with self._lock:   # read, check and write without interruption
                return action(match.group(1), request.body)

        # DELETE /accounts/{id}
        if method == "DELETE" and re.fullmatch(r"/accounts/[^/]+", path):
            account_id = path.split("/accounts/")[1]
            with self._lock:
                return self._close_account(account_id)

        return ServiceResponse(404, {"error": f"Route not found: {method} {path}"})

    # ------------------------------------------------------------------
    # Route handlers
    # ------------------------------------------------------------------

    def _list_accounts(self, request: ServiceRequest) -> ServiceResponse:
        filters = {}
        owner = request.params.get("owner")
        atype = request.params.get("type")

        spec = None
        if owner:
            spec = OwnerSpec(owner)
        if atype:
            type_spec = TypeSpec(atype)
            spec = (spec & type_spec) if spec else type_spec

        page = self._repo.find(spec, page=1, page_size=1000)
        accounts = [a.get_info() for a in page.items]
        return ServiceResponse(200, {
            "accounts": accounts,
            "count":    len(accounts),
        })

    def _get_account(self, account_id: str) -> ServiceResponse:
        account = self._repo.find_by_id(account_id)
        if account is None:
            return ServiceResponse(404, {
                "error": f"Account {account_id} not found.",
                "code":  "ACCOUNT_NOT_FOUND",
            })
        info = account.get_info()
        # Include min_possible_balance for TransactionService validation
        info["min_possible_balance"] = account.min_possible_balance
        info["daily_limit"] = getattr(account, "daily_limit", None)   # None: no limit
        info["status"] = "CLOSED" if self._repo.is_closed(account_id) else "ACTIVE"
        return ServiceResponse(200, info)

    def _get_profile(self, account_id: str) -> ServiceResponse:
        """
        What a caller may remember for a while (Day 17): nothing here is
        ever used to decide whether money can move.
        """
        response = self._get_account(account_id)
        if not response.ok:
            return response
        return ServiceResponse(200, {
            name: response.body[name]
            for name in ("account_id", "owner_name", "account_type", "created_at")
        })

    def _create_account(self, request: ServiceRequest) -> ServiceResponse:
        body = request.body
        try:
            cmd = CreateAccountCommand(
                owner_name=body.get("owner_name", ""),
                account_type=body.get("account_type", "current"),
                initial_deposit=float(body.get("initial_deposit", 0.0)),
                initiated_by=body.get("initiated_by", "api"),
                owner_id=body.get("owner_id"),
            )
        except (ValueError, TypeError) as e:
            return ServiceResponse(422, {"error": str(e), "code": "VALIDATION_ERROR"})

        result = self._app.create_account(cmd)
        if result.success:
            return ServiceResponse(201, result.data)
        return ServiceResponse(422, {"error": result.error, "code": result.error_code})

    def _move(self, account_id: str, body: dict) -> ServiceResponse:
        """
        Debit (amount < 0) or credit (amount > 0) an account.

        The caller says how much, never what the balance becomes: only this
        service knows it, and only this service applies the account's rules.
        operation_id makes the request safe to repeat: the same movement is
        never applied twice.
        """
        amount, operation_id = body.get("amount"), body.get("operation_id")
        if not isinstance(amount, (int, float)) or not is_valid_balance(amount) or amount == 0:
            return self._refuse("VALIDATION_ERROR", f"Amount must be a non-zero number, got {amount}.")
        if not isinstance(operation_id, str) or not operation_id:
            return self._refuse("VALIDATION_ERROR", "operation_id is required.")

        account = self._repo.find_by_id(account_id)
        if account is None:
            return self._account_not_found(account_id)

        known = self._repo.find_operation(operation_id)
        if known is not None:
            if known["status"] == "VOID":
                return self._refuse("OPERATION_CANCELLED",
                                    f"Operation {operation_id} was cancelled.")
            if (known["account_id"], known["amount"]) != (account_id, amount):
                return self._refuse("OPERATION_MISMATCH",
                                    f"Operation {operation_id} was used for another movement.")
            if known["status"] == "REVERSED":
                return self._refuse("OPERATION_CANCELLED",
                                    f"Operation {operation_id} was reversed.")
            return self._moved(account, applied=False)

        if self._repo.is_closed(account_id):
            return self._refuse("ACCOUNT_CLOSED", f"Account {account_id} is closed.")
        if amount < 0:
            refusal = self._refuse_debit(account, -amount)
            if refusal:
                return refusal

        self._apply(account, operation_id, amount, "APPLIED",
                    body.get("description") or ("Credit" if amount > 0 else "Debit"), amount)
        return self._moved(account, applied=True)

    def _reverse(self, account_id: str, body: dict) -> ServiceResponse:
        """
        Undo a movement with the opposite movement — never by putting an
        old balance back, which would erase whatever happened since.

        The caller may not know whether the movement took place. If it did
        not, it is marked as cancelled, and refused should it arrive late.
        """
        operation_id = body.get("operation_id")
        if not isinstance(operation_id, str) or not operation_id:
            return self._refuse("VALIDATION_ERROR", "operation_id is required.")
        account = self._repo.find_by_id(account_id)
        if account is None:
            return self._account_not_found(account_id)

        known = self._repo.find_operation(operation_id)
        if known is None:
            self._repo.save_with_operation(account, {
                "operation_id": operation_id, "account_id": account_id,
                "amount": 0.0, "status": "VOID",
            })
            return self._moved(account, applied=False)
        if known["account_id"] != account_id:
            return self._refuse("OPERATION_MISMATCH",
                                f"Operation {operation_id} belongs to another account.")
        if known["status"] != "APPLIED":
            return self._moved(account, applied=False)   # already undone

        if self._repo.is_closed(account_id):
            return self._refuse("ACCOUNT_CLOSED", f"Account {account_id} is closed.")
        if account.balance - known["amount"] < account.min_possible_balance:
            return self._insufficient_funds(account, known["amount"])

        self._apply(account, operation_id, known["amount"], "REVERSED",
                    f"Reversal of {operation_id}", -known["amount"])
        return self._moved(account, applied=True)

    def _apply(self, account, operation_id: str, amount: float, status: str,
               description: str, change: float) -> None:
        before = account._balance, account._history
        account._history = TransactionHistory.from_records(list(before[1]._records))
        account._balance += change
        account._record(description, change)
        try:
            self._repo.save_with_operation(account, {
                "operation_id": operation_id, "account_id": account.account_id,
                "amount": amount, "status": status,
            })
        except Exception:
            account._balance, account._history = before
            raise

    def _refuse_debit(self, account, amount: float) -> Optional[ServiceResponse]:
        if account.balance - amount < account.min_possible_balance:
            return self._insufficient_funds(account, amount)
        limit = getattr(account, "daily_limit", None)
        if limit is not None and amount > limit:
            return self._refuse(
                "LIMIT_EXCEEDED",
                f"Amount {amount:.2f} exceeds the account limit of {limit:.2f} EUR.",
            )
        return None

    def _insufficient_funds(self, account, amount: float) -> ServiceResponse:
        return self._refuse("INSUFFICIENT_FUNDS", (
            f"Insufficient funds. Balance: {account.balance:.2f}, "
            f"required: {amount:.2f}, minimum: {account.min_possible_balance:.2f}."
        ))

    @staticmethod
    def _refuse(code: str, error: str) -> ServiceResponse:
        return ServiceResponse(422, {"error": error, "code": code})

    @staticmethod
    def _account_not_found(account_id: str) -> ServiceResponse:
        return ServiceResponse(404, {
            "error": f"Account {account_id} not found.",
            "code":  "ACCOUNT_NOT_FOUND",
        })

    @staticmethod
    def _moved(account, applied: bool) -> ServiceResponse:
        """applied is False when there was nothing left to do."""
        return ServiceResponse(200, {
            "account_id": account.account_id,
            "balance":    account.balance,
            "applied":    applied,
        })

    def _close_account(self, account_id: str) -> ServiceResponse:
        account = self._repo.find_by_id(account_id)
        if account is None:
            return ServiceResponse(404, {"error": f"Account {account_id} not found."})
        # Closing an account must not make money (or a debt) disappear
        if account.balance != 0:
            return ServiceResponse(422, {
                "error": (
                    f"Account {account_id} still holds {account.balance:.2f} EUR. "
                    "Bring it to zero before closing it."
                ),
                "code": "ACCOUNT_NOT_EMPTY",
            })
        self._repo.close(account_id)
        return ServiceResponse(200, {"account_id": account_id, "status": "CLOSED"})

    # ------------------------------------------------------------------
    # Direct access for testing
    # ------------------------------------------------------------------

    @property
    def repository(self):
        return self._repo

    @property
    def app(self) -> BankApplicationService:
        return self._app
