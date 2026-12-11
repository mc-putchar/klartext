"""Read-only connector contracts. The scaffold reads local exports."""

import re
from collections.abc import Sequence
from typing import Protocol

from .evidence import Evidence, available_slots


class Mailbox(Protocol):
    """A Gmail adapter can implement this with an approved account search."""

    def search(self, reference: str) -> list[Evidence]: ...


class Calendar(Protocol):
    """Only the user's availability, never the office's availability."""

    def free_slots(self, start_iso: str, end_iso: str, timezone: str) -> list[str]: ...


class LocalMailbox:
    def __init__(self, evidence: Sequence[Evidence]):
        self.messages = [item for item in evidence if item.kind == "email"]

    def search(self, reference: str) -> list[Evidence]:
        key = reference.strip().casefold()
        if not key:
            raise ValueError("Provide a case reference to search for.")
        pattern = re.compile(rf"(?<![\w-]){re.escape(key)}(?![\w-])")
        return [
            message
            for message in self.messages
            if pattern.search(message.text.casefold())
        ]


class LocalCalendar:
    def __init__(self, evidence: Sequence[Evidence]):
        self.calendars = [item for item in evidence if item.kind == "calendar"]

    def free_slots(self, start_iso: str, end_iso: str, timezone: str) -> list[str]:
        if not self.calendars or any(not item.text.strip() for item in self.calendars):
            raise ValueError(
                "Calendar availability is unknown: no readable calendar export."
            )
        return available_slots(self.calendars, start_iso, end_iso, timezone)
