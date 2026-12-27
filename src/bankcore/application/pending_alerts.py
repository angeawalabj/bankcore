"""
BankCore — Day 14: PendingAlerts
==================================
Holds announcements back until the accounts are saved.

A database can roll back; an SMS cannot. TransactionService publishes its
event as soon as the money has moved in memory — before anything is stored.
Use Cases therefore hand it a PendingAlerts instead of the real system:

    pending = PendingAlerts(container.alert_system)
    ... execute the operation, save the accounts ...
    pending.release()     # saved for good: now tell the world

If the save fails, release() is never reached and nothing is announced.

One instance per operation: never share it between two requests, or one
would announce the other's events.
"""

from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bankcore.protocols import AlertProtocol


class PendingAlerts:
    """Same publish() as the real alert system, but it only takes notes."""

    def __init__(self, alert_system: "AlertProtocol") -> None:
        self._alert_system = alert_system
        self._events: list = []

    def publish(self, event) -> int:
        self._events.append(event)
        return 0   # nobody has been notified yet

    def release(self) -> None:
        """Announce everything noted so far, in order, exactly once."""
        events, self._events = self._events, []
        for event in events:
            self._alert_system.publish(event)
