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

from bankcore.services.shared.service_client import (
    ATTEMPTS_HEADER, NEVER_SENT, ServiceResponse,
)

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
    """
    A refusal (4xx) is an answer. A breakdown (5xx) tells us nothing —
    unless we know that the request never left.
    """
    return response.status_code >= 500 and response.body.get("code") not in NEVER_SENT


def _insist(post: Post, path: str, body: dict) -> ServiceResponse:
    doubt = None   # an earlier attempt whose outcome is unknown
    for _ in range(ATTEMPTS):
        try:
            response = post(path, body)
        except Exception as error:
            response = ServiceResponse(503, {"error": str(error), "code": "SERVICE_ERROR"})
        if response.body.get("code") in NEVER_SENT:
            return doubt or response   # this one never left, but an earlier one may have
        if not is_uncertain(response):
            return response
        doubt = response
        if ATTEMPTS_HEADER in response.headers:
            break   # the client below already insisted: once is enough
    return doubt
