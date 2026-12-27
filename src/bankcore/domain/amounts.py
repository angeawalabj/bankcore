"""
BankCore — What counts as an amount of money
==============================================
The single definition used by accounts, commands and services.

Always ask "is this a valid amount?", never "is this amount wrong?".
float("nan") compares False with everything, so `amount <= 0` does not catch
it, and neither does `amount > balance`: it would go through every check and
turn both balances into nan.
"""

import math


def is_positive_amount(amount: float) -> bool:
    """True for a finite number strictly above zero."""
    return math.isfinite(amount) and amount > 0


def is_valid_balance(amount: float) -> bool:
    """True for any finite number: a balance may be zero or overdrawn."""
    return math.isfinite(amount)
