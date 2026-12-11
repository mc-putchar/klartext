import pytest

from klartext.connectors import LocalCalendar, LocalMailbox
from klartext.evidence import Evidence


def test_reference_search_only_returns_mail_in_the_case():
    def item(identifier, kind, text):
        return Evidence(
            id=identifier, kind=kind, text=text, source=identifier, page=None
        )

    mailbox = LocalMailbox(
        [
            item("letter.png", "letter", "Case Z-45"),
            item("moved.eml", "email", "Your case Z-45: location change"),
            item("different-case.eml", "email", "Reference Z-450: time change"),
            item("other.eml", "email", "Another reference"),
        ]
    )
    assert [entry.source for entry in mailbox.search(" z-45 ")] == ["moved.eml"]
    with pytest.raises(ValueError):
        mailbox.search(" ")


def test_missing_calendar_is_unknown_not_an_empty_schedule():
    with pytest.raises(ValueError, match="unknown"):
        LocalCalendar([]).free_slots("2027-03-01", "2027-03-02", "Europe/Berlin")
