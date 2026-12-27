"""
BankCore — Day 23: Saga Pattern
=================================
Orchestrated saga for distributed transactions.

A Saga is a sequence of local transactions with compensation steps.
If any step fails, all completed steps are compensated in reverse order.

Design decisions:
  - Orchestration (not choreography): SagaOrchestrator directs all steps
  - Each step has execute() and compensate() — compensation is always defined
  - Saga state is tracked: PENDING → RUNNING → COMPLETED/COMPENSATING/...
  - Movements carry a number: repeating one never applies it twice
  - A step without an answer is compensated too: it may have taken place
  - Steps are pure functions: no global state, fully testable in isolation

Connection to Day 16 (Microservices):
  Each step calls a service through ServiceClient.
  The saga coordinates between services without coupling them.

Limit: the log lives in memory. If the program stops halfway, nobody
remembers that something was left to undo.
"""

from __future__ import annotations
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any, Optional

from bankcore.domain.amounts import is_positive_amount


# ---------------------------------------------------------------------------
# Saga State
# ---------------------------------------------------------------------------

class SagaStatus(Enum):
    PENDING      = auto()   # created, not started
    RUNNING      = auto()   # steps executing
    COMPLETED    = auto()   # all steps succeeded
    COMPENSATING = auto()   # a step failed, compensating in reverse
    COMPENSATED  = auto()   # compensation complete (original state restored)
    FAILED       = auto()   # compensation also failed — needs manual intervention


# ---------------------------------------------------------------------------
# Step result
# ---------------------------------------------------------------------------

@dataclass
class StepResult:
    """Result of a single saga step (execute or compensate)."""
    success:    bool
    step_name:  str
    data:       dict = field(default_factory=dict)
    error:      str  = ""
    duration_ms: float = 0.0
    uncertain:  bool = False   # no answer: the step may have taken place

    @classmethod
    def ok(cls, step_name: str, **data) -> "StepResult":
        return cls(success=True, step_name=step_name, data=data)

    @classmethod
    def fail(cls, step_name: str, error: str, uncertain: bool = False) -> "StepResult":
        return cls(success=False, step_name=step_name, error=error, uncertain=uncertain)


# ---------------------------------------------------------------------------
# SagaStep — abstract
# ---------------------------------------------------------------------------

class SagaStep(ABC):
    """
    One step in a Saga.
    Must implement both execute() and compensate().
    Compensation must always be defined — even if it's a no-op.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable step name for logging and debugging."""

    @abstractmethod
    def execute(self, context: dict) -> StepResult:
        """
        Execute this step.
        context: shared dict passed between steps (accumulates results).
        Returns StepResult with success=True and any output data.
        """

    @abstractmethod
    def compensate(self, context: dict) -> StepResult:
        """
        Undo this step's effects. Also called for a step that gave no
        answer: it must do nothing if the step never took place.
        context: same dict as execute() — contains step outputs needed for undo.
        Must not raise — return StepResult.fail() instead.
        """


# ---------------------------------------------------------------------------
# Saga execution log
# ---------------------------------------------------------------------------

@dataclass
class SagaEvent:
    """One entry in the saga's execution log."""
    timestamp:  str
    event_type: str   # "step_started", "step_completed", "step_failed", etc.
    step_name:  str   = ""
    details:    dict  = field(default_factory=dict)


# ---------------------------------------------------------------------------
# SagaOrchestrator
# ---------------------------------------------------------------------------

class SagaOrchestrator:
    """
    Orchestrates a sequence of steps with automatic compensation on failure.

    Usage:
        saga = SagaOrchestrator("international-transfer-saga")
        saga.add_step(DebitSourceStep(account_service))
        saga.add_step(ConvertCurrencyStep(fx_service))
        saga.add_step(CreditDestinationStep(account_service))

        result = saga.execute({"from_id": "ACC-001", "amount": 100.0, ...})
        if not result.success:
            print(f"Saga failed at step: {result.failed_step}")
            print(f"Status: {result.status}")  # COMPENSATED or FAILED
    """

    def __init__(self, name: str) -> None:
        self.name       = name
        self.saga_id    = uuid.uuid4().hex.upper()
        self._steps:    list[SagaStep] = []
        self._status    = SagaStatus.PENDING
        self._log:      list[SagaEvent] = []
        self._context:  dict = {}
        self._completed_steps: list[SagaStep] = []

    def add_step(self, step: SagaStep) -> "SagaOrchestrator":
        self._steps.append(step)
        return self

    def execute(self, initial_context: dict = None) -> "SagaResult":
        """
        Execute all steps in order.
        On failure: compensate completed steps in reverse order.
        One saga is one business operation: it can only run once.
        """
        import time
        if self._status is not SagaStatus.PENDING:
            raise RuntimeError(f"Saga {self.saga_id} has already run ({self._status.name}).")
        self._context = dict(initial_context or {})
        self._context["saga_id"] = self.saga_id
        self._status  = SagaStatus.RUNNING
        self._log_event("saga_started", details={"steps": len(self._steps)})

        start = time.monotonic()

        # Forward pass
        failed_step   = None
        failed_result = None

        for step in self._steps:
            self._log_event("step_started", step.name)
            step_start = time.monotonic()

            try:
                result = step.execute(self._context)
                result.duration_ms = (time.monotonic() - step_start) * 1000
            except Exception as exc:
                result = StepResult.fail(step.name, str(exc), uncertain=True)
                result.duration_ms = (time.monotonic() - step_start) * 1000

            if result.success:
                self._context.update(result.data)
                self._completed_steps.append(step)
                self._log_event("step_completed", step.name,
                                details={"duration_ms": result.duration_ms})
            else:
                failed_step   = step
                failed_result = result
                self._log_event("step_failed", step.name,
                                details={"error": result.error})
                break

        if failed_step is None:
            # All steps succeeded
            self._status = SagaStatus.COMPLETED
            self._log_event("saga_completed")
            return SagaResult(
                success=True,
                saga_id=self.saga_id,
                status=self._status,
                context=self._context,
                log=self._log,
                duration_ms=(time.monotonic() - start) * 1000,
            )

        # Compensation pass — reverse order
        self._status = SagaStatus.COMPENSATING
        self._log_event("saga_compensating",
                        details={"failed_step": failed_step.name})

        compensation_failed = False
        to_undo = list(self._completed_steps)
        if failed_result.uncertain:
            to_undo.append(failed_step)
        for step in reversed(to_undo):
            self._log_event("compensation_started", step.name)
            try:
                comp_result = step.compensate(self._context)
            except Exception as exc:
                comp_result = StepResult.fail(step.name, str(exc))

            if comp_result.success:
                self._log_event("compensation_completed", step.name)
            else:
                self._log_event("compensation_failed", step.name,
                                details={"error": comp_result.error})
                compensation_failed = True
                # Stop here. Going on could refund Alice while Bob still
                # has the money: a human must look at the log first.
                break

        self._status = SagaStatus.FAILED if compensation_failed else SagaStatus.COMPENSATED
        self._log_event("saga_ended",
                        details={"status": self._status.name})

        return SagaResult(
            success=False,
            saga_id=self.saga_id,
            status=self._status,
            context=self._context,
            log=self._log,
            failed_step=failed_step.name,
            failed_error=failed_result.error if failed_result else "",
            duration_ms=(time.monotonic() - start) * 1000,
        )

    def _log_event(
        self,
        event_type: str,
        step_name: str = "",
        details: dict = None,
    ) -> None:
        self._log.append(SagaEvent(
            timestamp=datetime.now().isoformat(),
            event_type=event_type,
            step_name=step_name,
            details=details or {},
        ))

    @property
    def status(self) -> SagaStatus:
        return self._status

    @property
    def log(self) -> list[SagaEvent]:
        return list(self._log)


# ---------------------------------------------------------------------------
# SagaResult
# ---------------------------------------------------------------------------

@dataclass
class SagaResult:
    """Final result of a saga execution."""
    success:      bool
    saga_id:      str
    status:       SagaStatus
    context:      dict
    log:          list[SagaEvent]
    failed_step:  str   = ""
    failed_error: str   = ""
    duration_ms:  float = 0.0

    def step_count(self, event_type: str = "step_completed") -> int:
        return sum(1 for e in self.log if e.event_type == event_type)

    def summary(self) -> str:
        return (
            f"Saga({self.saga_id}) {self.status.name} "
            f"in {self.duration_ms:.1f}ms — "
            f"steps_ok={self.step_count('step_completed')}"
            + (f" failed_at={self.failed_step}" if self.failed_step else "")
        )


# ---------------------------------------------------------------------------
# Concrete Steps for International Transfer Saga
# ---------------------------------------------------------------------------

def _post_to(account_service):
    from bankcore.services.shared.service_client import ServiceRequest
    return lambda path, body: account_service.handle(ServiceRequest("POST", path, body=body))


def _operation_id(context: dict, kind: str) -> str:
    """Same number for a step, its repetitions and its compensation."""
    return f"{context.setdefault('saga_id', uuid.uuid4().hex)}-{kind}"


def _movement(step: SagaStep, service, account_id: str, amount: float,
              context: dict, kind: str, prefix: str) -> StepResult:
    from bankcore.services.shared.movements import is_uncertain, move
    response = move(_post_to(service), account_id, amount,
                    _operation_id(context, kind), f"Transfer {context['saga_id']}")
    if not response.ok:
        return StepResult.fail(step.name, response.body.get("error", "No answer."),
                               uncertain=is_uncertain(response))
    return StepResult.ok(step.name, **{
        f"{kind}ed_amount": abs(amount),
        f"{prefix}_balance_after": response.body["balance"],
    })


def _reversal(step: SagaStep, service, account_id: str, context: dict, kind: str) -> StepResult:
    from bankcore.services.shared.movements import reverse
    response = reverse(_post_to(service), account_id, _operation_id(context, kind))
    if not response.ok:
        return StepResult.fail(step.name, f"Compensation failed: {response.body.get('error')}")
    return StepResult.ok(step.name, balance_after=response.body["balance"])


class DebitSourceStep(SagaStep):
    """
    Step 1: Debit the source account.
    Compensation: credit the source account back.
    """

    def __init__(self, account_service) -> None:
        self._svc = account_service

    @property
    def name(self) -> str:
        return "DebitSource"

    def execute(self, context: dict) -> StepResult:
        amount  = context.get("amount", 0)
        from_id = context.get("from_account_id", "")
        if not is_positive_amount(amount):
            return StepResult.fail(self.name, f"Amount must be positive, got {amount}.")
        if from_id == context.get("to_account_id"):
            return StepResult.fail(self.name, "Source and destination accounts must differ.")
        return _movement(self, self._svc, from_id, -amount, context, "debit", "source")

    def compensate(self, context: dict) -> StepResult:
        """Give back the amount — not the old balance."""
        return _reversal(self, self._svc, context.get("from_account_id", ""), context, "debit")


class ConvertCurrencyStep(SagaStep):
    """
    Step 2: Convert currency via FxService.
    Compensation: no-op (no money moved, just rate looked up).
    """

    def __init__(self, fx_rates: dict = None) -> None:
        # Simplified: in-memory rates (real: call FxService)
        self._rates = fx_rates or {
            ("EUR", "GBP"): 0.87,
            ("EUR", "USD"): 1.08,
            ("GBP", "EUR"): 1.15,
            ("USD", "EUR"): 0.93,
        }

    @property
    def name(self) -> str:
        return "ConvertCurrency"

    def execute(self, context: dict) -> StepResult:
        from_currency = context.get("from_currency", "EUR")
        to_currency   = context.get("to_currency",   "EUR")
        amount        = context.get("amount",         0)

        if from_currency == to_currency:
            return StepResult.ok(
                self.name,
                converted_amount=amount,
                rate=1.0,
                from_currency=from_currency,
                to_currency=to_currency,
            )

        rate = self._rates.get((from_currency, to_currency))
        if rate is None:
            return StepResult.fail(
                self.name,
                f"No exchange rate for {from_currency} → {to_currency}",
            )

        converted = round(amount * rate, 2)
        return StepResult.ok(
            self.name,
            converted_amount=converted,
            rate=rate,
            from_currency=from_currency,
            to_currency=to_currency,
        )

    def compensate(self, context: dict) -> StepResult:
        # No money was moved — nothing to undo
        return StepResult.ok(self.name, note="No compensation needed for FX lookup.")


class CreditDestinationStep(SagaStep):
    """
    Step 3: Credit the destination account.
    Compensation: debit the destination account back.
    """

    def __init__(self, account_service) -> None:
        self._svc = account_service

    @property
    def name(self) -> str:
        return "CreditDestination"

    def execute(self, context: dict) -> StepResult:
        amount = context.get("converted_amount", context.get("amount", 0))
        return _movement(self, self._svc, context.get("to_account_id", ""),
                         amount, context, "credit", "dest")

    def compensate(self, context: dict) -> StepResult:
        """Take the credited amount back."""
        return _reversal(self, self._svc, context.get("to_account_id", ""), context, "credit")


class NotifyStep(SagaStep):
    """
    Step 4: Send notifications.
    Compensation: send cancellation notice.
    """

    def __init__(self) -> None:
        self._sent:       list[dict] = []
        self._cancelled:  list[dict] = []

    @property
    def name(self) -> str:
        return "Notify"

    def execute(self, context: dict) -> StepResult:
        notification = {
            "type":       "transfer_completed",
            "from_id":    context.get("from_account_id"),
            "to_id":      context.get("to_account_id"),
            "amount":     context.get("amount"),
            "converted":  context.get("converted_amount"),
            "saga_id":    context.get("saga_id"),
        }
        self._sent.append(notification)
        return StepResult.ok(self.name, notification_sent=True)

    def compensate(self, context: dict) -> StepResult:
        cancellation = {
            "type":    "transfer_cancelled",
            "saga_id": context.get("saga_id"),
        }
        self._cancelled.append(cancellation)
        return StepResult.ok(self.name, cancellation_sent=True)

    @property
    def sent(self) -> list[dict]:
        return list(self._sent)

    @property
    def cancelled(self) -> list[dict]:
        return list(self._cancelled)


# ---------------------------------------------------------------------------
# InternationalTransferSaga — pre-wired saga
# ---------------------------------------------------------------------------

def create_international_transfer_saga(
    account_service,
    fx_rates: dict = None,
    notify_step: NotifyStep = None,
) -> SagaOrchestrator:
    """
    Factory that assembles the InternationalTransfer saga.

    Args:
        account_service: AccountService instance
        fx_rates:        optional dict of (from, to) → rate
        notify_step:     optional NotifyStep (for testing/inspection)
    """
    notify = notify_step or NotifyStep()
    saga   = SagaOrchestrator("international-transfer")
    saga.add_step(DebitSourceStep(account_service))
    saga.add_step(ConvertCurrencyStep(fx_rates))
    saga.add_step(CreditDestinationStep(account_service))
    saga.add_step(notify)
    return saga
