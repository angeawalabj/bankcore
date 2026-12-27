"""
BankCore — Unique identifiers (ADR-005)
=========================================
The single place where BankCore draws a number at random.

A UUID holds 122 random bits: two identical draws do not happen in practice.
Its first eight characters hold only 32, and at 77,000 accounts there is one
chance in two that two of them share a number. Never shorten one to store it.
"""

import uuid


def new_id() -> str:
    """A new identifier: 32 characters, digits and capital letters A to F."""
    return uuid.uuid4().hex.upper()
