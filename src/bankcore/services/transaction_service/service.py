"""
BankCore — Day 16: TransactionService (Microservice)
=====================================================
Autonomous microservice responsible for transaction processing.

Responsibilities:
  - Process transfers, deposits, withdrawals
  - Validate transaction rules (limits, funds availability)
  - Maintain its own transaction log
  - Call AccountService to read/update balances

NOT responsible for:
  - Account creation or management (AccountService's job)
  - Notification/alerts (future AlertService's job)

API surface:
  POST /transfers           → execute a transfer between accounts
  POST /deposits            → credit an account
  POST /withdrawals         → debit an account
  GET  /transactions/{id}   → get transaction details
  GET  /transactions        → list transactions (optional filter by account)

Microservices rule: TransactionService has its own data store (tx log).
It calls AccountService via ServiceClient — never imports it directly.
"""

from __future__ import annotations
import uuid
from datetime import datetime
from typing import Optional

from bankcore.services.shared.movements import is_uncertain, move, reverse
from bankcore.services.shared.observer import RequestObserver
from bankcore.services.shared.service_client import (
    ServiceClient, ServiceRequest, ServiceResponse,
)
from bankcore.domain.amounts import is_positive_amount
from bankcore.config_manager import ConfigManager
from bankcore.infrastructure.messaging.consumers import Topics
from bankcore.protocols import FakeConfig


class TransactionLog:
    """
    TransactionService's own data store.
    Stores transaction records independently of AccountService.
    """

    def __init__(self) -> None:
        self._records: list[dict] = []

    def append(self, record: dict) -> None:
        self._records.append({**record, "created_at": datetime.now().isoformat()})

    def find_by_id(self, tx_id: str) -> Optional[dict]:
        return next((r for r in self._records if r["tx_id"] == tx_id), None)

    def find_by_account(self, account_id: str) -> list[dict]:
        return [r for r in self._records if
                r.get("from_account_id") == account_id or
                r.get("to_account_id")   == account_id or
                r.get("account_id")      == account_id]

    def count(self) -> int:
        return len(self._records)

    def all(self) -> list[dict]:
        return list(self._records)


class TransactionMicroservice:
    """
    TransactionService microservice.

    Depends on AccountService via ServiceClient (injected).
    No direct import of AccountService classes.
    Communication is entirely through dict (JSON-like) messages.
    """

    SERVICE_NAME = "transaction-service"

    def __init__(
        self,
        account_client: ServiceClient,
        config: FakeConfig = None,
        bus=None,
    ) -> None:
        self._accounts = account_client
        self._log      = TransactionLog()
        self._config   = config or FakeConfig()
        self.observer  = RequestObserver(self.SERVICE_NAME)
        self._bus      = bus   # Day 18: without a bus, nothing is published

    # ------------------------------------------------------------------
    # HTTP-style router
    # ------------------------------------------------------------------

    def handle(self, request: ServiceRequest) -> ServiceResponse:
        """Answer a request, and note how it went (Day 20)."""
        response  = self.observer.handle(request, self._route)
        operation = request.path.strip("/")
        if request.method.upper() == "POST" and operation in self._OPERATIONS:
            self._count(operation, request, response)
        return response

    _OPERATIONS = ("transfers", "deposits", "withdrawals")

    def _count(self, operation: str, request: ServiceRequest, response: ServiceResponse) -> None:
        metrics = self.observer.metrics
        if response.ok:
            metrics.increment(f"{operation}_total")
            metrics.observe(f"{operation}_amount_eur", float(request.body["amount"]))
        elif response.status_code >= 500:
            metrics.increment(f"{operation}_failed_total")
        else:
            metrics.increment(f"{operation}_refused_total")

    def _route(self, request: ServiceRequest) -> ServiceResponse:
        method = request.method.upper()
        path   = request.path.rstrip("/")

        if method == "POST" and path == "/transfers":
            response = self._transfer(request)
            if not response.ok:
                self._publish_refusal(request.body, response)
            return response

        if method == "POST" and path == "/deposits":
            return self._deposit(request)

        if method == "POST" and path == "/withdrawals":
            return self._withdrawal(request)

        if method == "GET" and path == "/transactions":
            return self._list_transactions(request)

        if method == "GET" and path.startswith("/transactions/"):
            tx_id = path.split("/transactions/")[1]
            return self._get_transaction(tx_id)

        return ServiceResponse(404, {"error": f"Route not found: {method} {path}"})

    # ------------------------------------------------------------------
    # Route handlers
    # ------------------------------------------------------------------

    def _transfer(self, request: ServiceRequest) -> ServiceResponse:
        """
        POST /transfers — move funds between two accounts.

        Flow (sequence diagram in docs/jour-16/README.md):
          1. Validate request body
          2. Check that the destination can receive money (costs nothing)
          3. Ask AccountService to debit the source: it applies its rules
          4. Ask it to credit the destination; undo everything on failure
          5. Log transaction record
          6. Publish what happened (Day 18)
          7. Return result
        """
        body = request.body
        from_id = body.get("from_account_id", "")
        to_id   = body.get("to_account_id",   "")
        amount  = body.get("amount", 0)

        # Step 1: Basic validation
        if not from_id or not to_id:
            return ServiceResponse(422, {
                "error": "from_account_id and to_account_id are required.",
                "code":  "VALIDATION_ERROR",
            })
        if from_id == to_id:
            return ServiceResponse(422, {
                "error": "Source and destination accounts must differ.",
                "code":  "VALIDATION_ERROR",
            })
        try:
            amount = float(amount)
        except (ValueError, TypeError):
            return ServiceResponse(422, {"error": "Invalid amount.", "code": "VALIDATION_ERROR"})

        if not is_positive_amount(amount):
            return ServiceResponse(422, {
                "error": "Amount must be positive.",
                "code": "VALIDATION_ERROR",
            })

        max_amount = self._config.get("limits.max_transfer_amount", 50_000.0)
        if amount > max_amount:
            return ServiceResponse(422, {
                "error": f"Amount {amount} exceeds limit {max_amount}.",
                "code": "LIMIT_EXCEEDED",
            })

        # Step 2: Start with what costs nothing and undoes nothing
        to_resp = self._accounts.get(f"/accounts/{to_id}")
        if not to_resp.ok:
            return ServiceResponse(to_resp.status_code, to_resp.body)
        refusal = self._refuse_if_closed(to_resp.body)
        if refusal:
            return refusal

        # Steps 3 and 4: move the money
        tx_id = f"TX-{str(uuid.uuid4())[:8].upper()}"
        done, failure = self._move_both(tx_id, from_id, to_id, amount)
        if failure:
            return failure
        new_from, new_to = done

        # Step 5: Log the transaction
        self._log.append({
            "tx_id":           tx_id,
            "type":            "TRANSFER",
            "from_account_id": from_id,
            "to_account_id":   to_id,
            "amount":          amount,
            "from_balance_after": new_from,
            "to_balance_after":  new_to,
            "initiated_by":    body.get("initiated_by", "api"),
        })

        # Step 6: Tell whoever is interested — the money has already moved
        self._publish(Topics.TRANSFER_COMPLETED, {
            "tx_id": tx_id,
            "from_account_id": from_id,
            "to_account_id":   to_id,
            "amount":          amount,
            "from_balance_after": new_from,
            "to_balance_after":   new_to,
        })
        self._publish_balance(from_id, new_from)
        self._publish_balance(to_id, new_to)

        # Step 7: Return result
        return ServiceResponse(200, {
            "tx_id":             tx_id,
            "success":           True,
            "from_account_id":   from_id,
            "to_account_id":     to_id,
            "amount":            amount,
            "from_balance_after": new_from,
            "to_balance_after":   new_to,
        })

    def _move_both(self, tx_id: str, from_id: str, to_id: str, amount: float):
        """
        Debit then credit. Returns ((balance, balance), None), or
        (None, failure) once everything has been undone.
        """
        reference   = uuid.uuid4().hex
        debit_id    = f"{reference}-debit"
        credit_id   = f"{reference}-credit"
        post        = self._accounts.post

        debit = move(post, from_id, -amount, debit_id, f"Transfer {tx_id}")
        if not debit.ok:
            # No answer: the money may have left. A refusal: it has not.
            undone = not is_uncertain(debit) or reverse(post, from_id, debit_id).ok
            return None, self._failed(tx_id, debit, undone)

        credit = move(post, to_id, amount, credit_id, f"Transfer {tx_id}")
        if not credit.ok:
            undone = not is_uncertain(credit) or reverse(post, to_id, credit_id).ok
            # Give Alice her money back only if Bob is sure not to have it
            undone = undone and reverse(post, from_id, debit_id).ok
            return None, self._failed(tx_id, credit, undone)

        return (debit.body["balance"], credit.body["balance"]), None

    def _move_one(self, account_id: str, amount: float, description: str):
        """One movement. Returns (new balance, None) or (None, failure)."""
        operation_id = uuid.uuid4().hex
        response = move(self._accounts.post, account_id, amount, operation_id, description)
        if response.ok:
            return response.body["balance"], None
        undone = (
            not is_uncertain(response)
            or reverse(self._accounts.post, account_id, operation_id).ok
        )
        return None, self._failed(operation_id, response, undone)

    @staticmethod
    def _failed(reference: str, response: ServiceResponse, undone: bool) -> ServiceResponse:
        if undone:
            return ServiceResponse(response.status_code, response.body)
        return ServiceResponse(503, {
            "error": f"Operation {reference} was interrupted and must be checked by hand.",
            "code":  "NEEDS_ATTENTION",
        })

    def _deposit(self, request: ServiceRequest) -> ServiceResponse:
        body       = request.body
        account_id = body.get("account_id", "")
        amount     = body.get("amount", 0)

        if not account_id:
            return ServiceResponse(422, {"error": "account_id required.", "code": "VALIDATION_ERROR"})
        try:
            amount = float(amount)
        except (ValueError, TypeError):
            return ServiceResponse(422, {"error": "Invalid amount.", "code": "VALIDATION_ERROR"})
        if not is_positive_amount(amount):
            return ServiceResponse(422, {"error": "Amount must be positive.", "code": "VALIDATION_ERROR"})

        new_balance, failure = self._move_one(account_id, amount, "Deposit")
        if failure:
            return failure

        tx_id = f"TX-{str(uuid.uuid4())[:8].upper()}"
        self._log.append({
            "tx_id":       tx_id,
            "type":        "DEPOSIT",
            "account_id":  account_id,
            "amount":      amount,
            "balance_after": new_balance,
            "initiated_by": body.get("initiated_by", "api"),
        })

        self._publish(Topics.DEPOSIT_COMPLETED, {
            "tx_id": tx_id, "account_id": account_id,
            "amount": amount, "balance_after": new_balance,
        })
        self._publish_balance(account_id, new_balance)

        return ServiceResponse(200, {
            "tx_id":        tx_id,
            "success":      True,
            "account_id":   account_id,
            "amount":       amount,
            "balance_after": new_balance,
        })

    def _withdrawal(self, request: ServiceRequest) -> ServiceResponse:
        body       = request.body
        account_id = body.get("account_id", "")
        amount     = body.get("amount", 0)

        if not account_id:
            return ServiceResponse(422, {"error": "account_id required.", "code": "VALIDATION_ERROR"})
        try:
            amount = float(amount)
        except (ValueError, TypeError):
            return ServiceResponse(422, {"error": "Invalid amount.", "code": "VALIDATION_ERROR"})
        if not is_positive_amount(amount):
            return ServiceResponse(422, {"error": "Amount must be positive.", "code": "VALIDATION_ERROR"})

        new_balance, failure = self._move_one(account_id, -amount, "Withdrawal")
        if failure:
            return failure

        tx_id = f"TX-{str(uuid.uuid4())[:8].upper()}"
        self._log.append({
            "tx_id":        tx_id,
            "type":         "WITHDRAWAL",
            "account_id":   account_id,
            "amount":       amount,
            "balance_after": new_balance,
            "initiated_by": body.get("initiated_by", "api"),
        })

        self._publish(Topics.WITHDRAWAL_COMPLETED, {
            "tx_id": tx_id, "account_id": account_id,
            "amount": amount, "balance_after": new_balance,
        })
        self._publish_balance(account_id, new_balance)

        return ServiceResponse(200, {
            "tx_id":        tx_id,
            "success":      True,
            "account_id":   account_id,
            "amount":       amount,
            "balance_after": new_balance,
        })

    # ------------------------------------------------------------------
    # News for the other services (Day 18)
    # ------------------------------------------------------------------

    def _publish(self, topic: str, payload: dict) -> None:
        if self._bus is not None:
            self._bus.publish(topic, payload, source=self.SERVICE_NAME)

    def _publish_balance(self, account_id: str, balance: float) -> None:
        self._publish(Topics.BALANCE_UPDATED, {"account_id": account_id, "balance": balance})

    def _publish_refusal(self, body: dict, response: ServiceResponse) -> None:
        """A refused transfer is news; an unreadable request is not."""
        if response.body.get("code") == "VALIDATION_ERROR":
            return
        self._publish(Topics.TRANSFER_FAILED, {
            "from_account_id": body.get("from_account_id"),
            "to_account_id":   body.get("to_account_id"),
            "amount":          float(body["amount"]),
            "reason":          response.body.get("error"),
        })

    # ------------------------------------------------------------------
    # Rules stated by AccountService, applied here
    # ------------------------------------------------------------------

    @staticmethod
    def _refuse_if_closed(account: dict) -> Optional[ServiceResponse]:
        if account.get("status") != "CLOSED":
            return None
        return ServiceResponse(422, {
            "error": f"Account {account.get('account_id')} is closed.",
            "code":  "ACCOUNT_CLOSED",
        })

    def _list_transactions(self, request: ServiceRequest) -> ServiceResponse:
        account_id = request.params.get("account_id")
        if account_id:
            records = self._log.find_by_account(account_id)
        else:
            records = self._log.all()
        return ServiceResponse(200, {"transactions": records, "count": len(records)})

    def _get_transaction(self, tx_id: str) -> ServiceResponse:
        record = self._log.find_by_id(tx_id)
        if record is None:
            return ServiceResponse(404, {
                "error": f"Transaction {tx_id} not found.",
                "code":  "TX_NOT_FOUND",
            })
        return ServiceResponse(200, record)

    # ------------------------------------------------------------------
    # Direct access for testing
    # ------------------------------------------------------------------

    @property
    def transaction_log(self) -> TransactionLog:
        return self._log

    @property
    def account_client(self) -> ServiceClient:
        return self._accounts
