"""
BankCore — Day 23: moving money through AccountService
========================================================
Used by TransactionService and by the saga. Both need the same care when
AccountService does not answer: "no answer" is not "no".

Repeating a request is safe because each movement carries its own number
(operation_id): AccountService never applies the same one twice.
"""

from __future__ import annotations
from typing import Callable

from bankcore.services.shared.service_client import ServiceResponse

# post(path, body) -> ServiceResponse
Post = Callable[[str, dict], ServiceResponse]

ATTEMPTS = 3


def move(post: Post, account_id: str, amount: float, operation_id: str,
         description: str = "") -> ServiceResponse:
    """Debit (amount < 0) or credit (amount > 0) an account."""
    return _insist(post, f"/accounts/{account_id}/movements", {
        "amount": amount, "operation_id": operation_id, "description": description,
    })


def reverse(post: Post, account_id: str, operation_id: str) -> ServiceResponse:
    """Undo a movement, whether or not we know that it took place."""
    return _insist(post, f"/accounts/{account_id}/reversals", {"operation_id": operation_id})


def is_uncertain(response: ServiceResponse) -> bool:
    """A refusal (4xx) is an answer. A breakdown (5xx) tells us nothing."""
    return response.status_code >= 500


def _insist(post: Post, path: str, body: dict) -> ServiceResponse:
    for _ in range(ATTEMPTS):
        try:
            response = post(path, body)
        except Exception as error:
            response = ServiceResponse(503, {"error": str(error), "code": "SERVICE_ERROR"})
        if not is_uncertain(response):
            break
    return response
