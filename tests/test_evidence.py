import shutil
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfWriter

from klartext.evidence import Evidence, OCRUnavailableError, available_slots, load_case

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "municipal-appointment"
BERLIN = "Europe/Berlin"


def test_case_scope_and_unreadable_files(tmp_path):
    case = tmp_path / "selected"
    docs = case / "documents"
    docs.mkdir(parents=True)
    (case / "letter.txt").write_text("Brief", encoding="utf-8")
    (case / "answer-key.txt").write_text("answer key", encoding="utf-8")
    private = tmp_path / "outside.txt"
    private.write_text("must never be read", encoding="utf-8")
    try:
        (docs / "link.txt").symlink_to(private)
    except OSError as exc:
        pytest.skip(
            f"case-scope symlink check needs permission to create a symlink: {exc}"
        )
    (docs / "unsupported.bin").write_bytes(b"not a supported document")
    (case / "mail").symlink_to(tmp_path, target_is_directory=True)
    shutil.copy(FIXTURE / "documents/stromrechnung.pdf", docs)
    pdf = PdfWriter()
    pdf.add_blank_page(width=100, height=100)
    pdf.write(docs / "blank.pdf")
    loaded = {item.id: item for item in load_case(case)}
    assert set(loaded) == {
        "letter.txt",
        "mail",
        "documents/link.txt",
        "documents/unsupported.bin",
        "documents/stromrechnung.pdf#page=1",
        "documents/blank.pdf#page=1",
    }
    assert loaded["letter.txt"].text == "Brief"
    assert loaded["documents/blank.pdf#page=1"].text == ""
    assert (
        loaded["documents/link.txt"].text
        == loaded["documents/unsupported.bin"].text
        == ""
    )
    assert loaded["mail"].text == ""
    bill = loaded["documents/stromrechnung.pdf#page=1"]
    assert (bill.kind, bill.source, bill.page) == (
        "document",
        "documents/stromrechnung.pdf",
        1,
    )
    assert "Lieferanschrift: Birkenweg 7, 27499 Lindenhafen" in bill.text


@pytest.mark.parametrize("source", ["letter.png", "letter.pdf"])
def test_missing_tesseract_is_actionable(tmp_path, monkeypatch, source):
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.delenv("KLARTEXT_TESSERACT", raising=False)
    monkeypatch.setattr("klartext.evidence.PROJECT_OCR", tmp_path / "no-ocr")
    if source.endswith(".pdf"):
        pdf = PdfWriter()
        pdf.add_blank_page(width=595, height=842)
        pdf.write(tmp_path / source)
    else:
        shutil.copy(FIXTURE / source, tmp_path)
    with pytest.raises(OCRUnavailableError, match="not found.*Install Tesseract"):
        load_case(tmp_path)


def test_mixed_pdf_keeps_original_page_numbers(tmp_path):
    scan = tmp_path / "scan.pdf"
    with Image.open(FIXTURE / "letter.png") as image:
        image.save(scan, resolution=200)
    pdf = PdfWriter()
    pdf.append(FIXTURE / "documents/stromrechnung.pdf")
    pdf.append(scan)
    pdf.write(tmp_path / "letter.pdf")
    try:
        bill, letter = load_case(tmp_path)
    except OCRUnavailableError as exc:
        pytest.skip(str(exc))
    assert bill.id == "letter.pdf#page=1" and "Hafenstrom" in bill.text
    assert letter.id == "letter.pdf#page=2" and "Einwohnerkarte" in letter.text


def test_ocr_budget_preserves_later_text_pages(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr("klartext.evidence._MAX_SCAN_PAGES", 0)
    pdf = PdfWriter()
    pdf.add_blank_page(width=595, height=842)
    pdf.append(FIXTURE / "documents/stromrechnung.pdf")
    pdf.write(tmp_path / "letter.pdf")
    skipped, readable = load_case(tmp_path)
    assert skipped.id == "letter.pdf#page=1" and skipped.text == ""
    assert "OCR budget" in caplog.text
    assert readable.id == "letter.pdf#page=2" and "Hafenstrom" in readable.text


def test_fictional_case_uses_real_ocr():
    try:
        case = load_case(FIXTURE)
    except OCRUnavailableError as exc:
        pytest.skip(str(exc))
    items = {item.kind: item for item in case}
    assert len(items) == len(case) == 4
    assert items["letter"].source == "letter.png" and items["letter"].page == 1
    assert "Einwohnerkarte" in items["letter"].text
    assert "19. Januar 2027" in items["letter"].text
    assert "Hafenstraße 18" in items["email"].text
    assert "5. Januar 2027" in items["document"].text
    assert available_slots(case, "2027-01-19", "2027-01-20", BERLIN) == [
        f"2027-01-19T{hour}:00:00+01:00" for hour in range(12, 17)
    ]


def calendar(event_properties):
    text = (
        "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Test//EN\nBEGIN:VEVENT\n"
        + event_properties
        + "\nEND:VEVENT\nEND:VCALENDAR"
    )
    return Evidence("calendar/test.ics", "calendar", text, "calendar/test.ics")


def test_calendar_blocks_partial_overlap_and_clips_query_to_workday():
    # UTC 09:00–09:05 blocks 10:00–11:00 in Berlin in January.
    event = calendar("DTSTART:20270115T090000Z\nDTEND:20270115T090500Z")
    openings = available_slots([event], "2027-01-15T09:15", "2027-01-18T10:59", BERLIN)
    assert openings == [
        *(f"2027-01-15T{hour}:00:00+01:00" for hour in range(11, 17)),
        "2027-01-18T09:00:00+01:00",
    ]


def test_calendar_honors_allday_exclusive_end_and_touching_events():
    friday = calendar("DTSTART;VALUE=DATE:20270115\nDTEND;VALUE=DATE:20270118")
    monday = calendar("DTSTART:20270118T100000\nDTEND:20270118T110000")
    assert available_slots(
        [friday, monday], "2027-01-15", "2027-01-18T12:00", BERLIN
    ) == [
        "2027-01-18T09:00:00+01:00",
        "2027-01-18T11:00:00+01:00",
    ]


@pytest.mark.parametrize(
    "properties",
    [
        "DTSTART:20270119T100000\nDTEND:20270119T110000\nRRULE:FREQ=WEEKLY",
        "DTSTART;TZID=Unknown/Zone:20270119T100000\nDTEND:20270119T110000",
        "DTSTART;TZID=Europe/Berlin:20271031T023000\nDTEND:20271031T043000",
        "DTSTART:20270119T100000",
    ],
)
def test_unsupported_calendar_cannot_report_false_free(properties):
    with pytest.raises(ValueError, match="calendar/test.ics"):
        available_slots([calendar(properties)], "2027-01-19", "2027-01-20", BERLIN)


def test_unavailable_calendar_cannot_report_false_free():
    with pytest.raises(ValueError, match="no calendar"):
        available_slots([], "2027-01-19", "2027-01-20", BERLIN)
    broken = Evidence("calendar/bad.ics", "calendar", "", "calendar/bad.ics")
    with pytest.raises(ValueError, match="calendar/bad.ics"):
        available_slots([broken], "2027-01-19", "2027-01-20", BERLIN)
