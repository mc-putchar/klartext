"""Read local case evidence and find hour-long openings in its calendars."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pypdfium2
from icalendar import Calendar
from pypdf import PdfReader

Kind = Literal["letter", "email", "document", "calendar"]
log = logging.getLogger(__name__)
_PDFIUM_LOCK = Lock()  # PDFium cannot render concurrently in Streamlit session threads.
_MAX_SCAN_PAGES = 8


@dataclass(frozen=True)
class Evidence:
    id: str
    kind: Kind
    text: str
    source: str
    page: int | None = None


class OCRUnavailableError(RuntimeError):
    """The required local OCR engine or one of its language models is missing."""


PROJECT_OCR = Path(__file__).resolve().parents[2] / ".tools" / "ocr"
_OCR_INSTALL = (
    "Install Tesseract and its German (deu) and English (eng) language data, "
    "for example with `uv run klartext setup`. Check `tesseract --list-langs`."
)


def tesseract_command() -> str:
    """Prefer KLARTEXT_TESSERACT, then PATH, then the copy installed by `klartext setup`."""
    if configured := os.environ.get("KLARTEXT_TESSERACT"):
        return configured
    if found := shutil.which("tesseract"):
        return found
    for local in (
        PROJECT_OCR / "bin" / "tesseract",
        PROJECT_OCR / "Library" / "bin" / "tesseract.exe",
    ):
        if local.is_file():
            return str(local)
    return "tesseract"


def check_ocr() -> str:
    """Return the Tesseract path when it can read German and English, else raise."""
    command = tesseract_command()
    try:
        languages = subprocess.run(
            [command, "--list-langs"],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (FileNotFoundError, PermissionError) as exc:
        raise OCRUnavailableError(
            f"Tesseract executable not found. {_OCR_INSTALL}"
        ) from exc
    if languages.returncode or not {"deu", "eng"} <= set(languages.stdout.split()):
        raise OCRUnavailableError(f"Tesseract cannot load deu+eng. {_OCR_INSTALL}")
    return command


def _ocr(path: Path) -> str:
    command = check_ocr()
    result = subprocess.run(
        [command, str(path), "stdout", "-l", "deu+eng"],
        check=False,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if (
        "Failed loading language" in result.stderr
        or "Error opening data file" in result.stderr
    ):
        raise OCRUnavailableError(
            f"Tesseract could not read its language data. {_OCR_INSTALL}"
        )
    if result.returncode:
        raise ValueError(
            result.stderr.strip() or f"Tesseract exit status {result.returncode}"
        )
    return result.stdout


def _ocr_pdf_page(path: Path, index: int) -> str:
    with TemporaryDirectory(prefix="klartext-scan-") as temp:
        image = Path(temp) / f"page-{index + 1}.pgm"
        with (
            _PDFIUM_LOCK,
            closing(pypdfium2.PdfDocument(path)) as pdf,
            closing(pdf[index]) as page,
        ):
            width, height = page.get_size()
            # Render at 200 dpi, scaling large pages down to at most 2800 px per side.
            scale = min(200 / 72, 2800 / max(width, height))
            with closing(
                page.render(scale=scale, grayscale=True, limit_image_cache=True)
            ) as bitmap:
                # PGM takes the packed grayscale buffer directly, without an image codec.
                if bitmap.stride != bitmap.width:
                    raise ValueError("unexpected grayscale bitmap stride")
                with image.open("wb") as output:
                    output.write(
                        f"P5\n{bitmap.width} {bitmap.height}\n255\n".encode("ascii")
                    )
                    output.write(bitmap.buffer)
        return _ocr(image)


def _pdf_pages(path: Path, *, ocr_scans: bool) -> Iterator[tuple[str, int, str]]:
    scanned = 0
    with path.open("rb") as stream:
        reader = PdfReader(stream)
        for index in range(len(reader.pages)):
            issue = "no readable text"
            try:
                text = reader.pages[index].extract_text() or ""
            except Exception as exc:  # noqa: BLE001 - a bad text layer may still render
                text, issue = "", str(exc)
            if ocr_scans and not text.strip():
                if scanned >= _MAX_SCAN_PAGES:
                    issue = (
                        f"letter OCR budget of {_MAX_SCAN_PAGES} scanned pages reached"
                    )
                else:
                    scanned += 1
                    try:
                        text = _ocr_pdf_page(path, index)
                    except OCRUnavailableError:
                        raise
                    except Exception as exc:  # noqa: BLE001 - isolate unrenderable pages
                        issue = str(exc)
            yield text, index + 1, issue


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in {"head", "script", "style"}:
            self.hidden += 1
        if tag in {"br", "div", "p", "tr", "li"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"head", "script", "style"} and self.hidden:
            self.hidden -= 1
        if tag in {"div", "p", "tr", "li"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _email_text(path: Path) -> str:
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    body = part.get_content()
    if part.get_content_type() == "text/html":
        parser = _HTMLText()
        parser.feed(body)
        parser.close()
        body = "".join(parser.parts)
    if not body.strip():
        return ""
    headers = [
        f"{key}: {message[key]}"
        for key in ("From", "To", "Date", "Subject")
        if key in message
    ]
    return "\n".join(headers) + "\n\n" + body.strip()


def _parse_calendar(text: str) -> Calendar:
    calendar = Calendar.from_ical(text)
    if calendar.name != "VCALENDAR":
        raise ValueError("expected a VCALENDAR")
    for component in calendar.walk():
        if component.errors:
            raise ValueError(f"{component.name}: {component.errors}")
    return calendar


def _file_evidence(path: Path, root: Path, kind: Kind) -> list[Evidence]:
    source = path.relative_to(root).as_posix()

    def record(
        text: str = "", page: int | None = None, issue: str = "no readable text"
    ) -> Evidence:
        identifier = source if page is None else f"{source}#page={page}"
        text = text.strip()
        if not text:
            log.warning("%s: %s", identifier, issue)
        return Evidence(identifier, kind, text, source, page)

    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError("expected a regular case file (symlinks are not followed)")
        suffix = path.suffix.lower()
        if suffix in {".png", ".jpg", ".jpeg"}:
            return [record(_ocr(path), page=1)]
        if suffix == ".pdf":
            return [
                record(*page) for page in _pdf_pages(path, ocr_scans=kind == "letter")
            ] or [record()]
        if suffix == ".eml":
            return [record(_email_text(path))]
        if suffix in {".txt", ".ics"}:
            text = path.read_text(encoding="utf-8-sig")
            if suffix == ".ics":
                _parse_calendar(text)
            return [record(text)]
        raise ValueError(f"unsupported file extension {suffix!r}")
    except OCRUnavailableError as exc:
        raise OCRUnavailableError(f"{source}: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - isolate third-party decoder failures by source
        # A bad attachment must remain visible and must not hide its siblings.
        return [record(issue=str(exc))]


def load_case(case_dir: Path) -> list[Evidence]:
    """Read letter.* and direct files in mail/, documents/, and calendar/.

    IDs are relative POSIX paths, with #page=N for images and PDF pages.
    Empty text means unreadable or unsupported. No fixture sidecars are used.
    """
    root = Path(case_dir).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    evidence: list[Evidence] = []
    for path in sorted(root.glob("letter.*")):
        evidence.extend(_file_evidence(path, root, "letter"))
    folders: dict[str, Kind] = {
        "mail": "email",
        "documents": "document",
        "calendar": "calendar",
    }
    for name, kind in folders.items():
        folder = root / name
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            # Do not walk a linked folder, even if it currently points inside the case.
            log.warning("%s: expected a case directory, not a link or file", name)
            evidence.append(Evidence(name, kind, "", name))
        elif folder.is_dir():
            for path in sorted(folder.iterdir()):
                evidence.extend(_file_evidence(path, root, kind))
    return evidence


def _as_utc(local: datetime, zone: ZoneInfo) -> datetime:
    """Interpret a floating clock time in zone, detecting DST gaps and folds."""
    if local.tzinfo is not None:
        return local.astimezone(UTC)
    first = local.replace(tzinfo=zone, fold=0)
    second = local.replace(tzinfo=zone, fold=1)
    if first.utcoffset() != second.utcoffset():
        raise ValueError(f"ambiguous or nonexistent local time: {local} in {zone.key}")
    return first.astimezone(UTC)


def _instant(event, key: str, zone: ZoneInfo) -> tuple[datetime, bool]:
    field = event[key]
    value = field.dt
    tzid = field.params.get("TZID")
    if isinstance(value, datetime):
        if tzid:
            # Require a known IANA zone; parsers may silently leave unknown TZIDs floating.
            return _as_utc(value.replace(tzinfo=None), ZoneInfo(str(tzid))), False
        return _as_utc(value, zone), False
    if isinstance(value, date) and not tzid:
        return _as_utc(datetime.combine(value, time()), zone), True
    raise ValueError(f"unsupported {key}: {value!r}")


def _busy_times(calendar: Calendar, zone: ZoneInfo) -> list[tuple[datetime, datetime]]:
    if str(calendar.get("VERSION")) != "2.0":
        raise ValueError("expected iCalendar VERSION:2.0")
    if str(calendar.get("CALSCALE", "GREGORIAN")).upper() != "GREGORIAN":
        raise ValueError("non-Gregorian calendars are unsupported")
    if any(
        key in calendar for key in ("DTSTART", "DTEND", "DURATION", "FREEBUSY", "RRULE")
    ):
        raise ValueError("found scheduling properties outside an event")
    if str(calendar.get("METHOD", "PUBLISH")).upper() != "PUBLISH":
        raise ValueError(
            "scheduling messages (METHOD other than PUBLISH) are unsupported"
        )
    if "X-WR-TIMEZONE" in calendar and str(calendar["X-WR-TIMEZONE"]) != zone.key:
        raise ValueError("calendar default timezone differs from the target timezone")
    busy = []
    for event in calendar.subcomponents:
        if event.name != "VEVENT":
            raise ValueError(f"unsupported calendar component: {event.name}")
        if any(
            key in event
            for key in ("RRULE", "RDATE", "EXDATE", "EXRULE", "RECURRENCE-ID")
        ):
            raise ValueError(
                "recurring events and recurrence overrides are unsupported"
            )
        if any(child.name != "VALARM" for child in event.subcomponents):
            raise ValueError("unsupported nested event component")
        if str(event.get("TRANSP", "")).upper() == "TRANSPARENT":
            continue
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start, all_day = _instant(event, "DTSTART", zone)
        if "DURATION" in event:
            raise ValueError("DURATION is unsupported; supply an explicit DTEND")
        if "DTEND" in event:
            end, end_all_day = _instant(event, "DTEND", zone)
            if all_day != end_all_day:
                raise ValueError("DTSTART and DTEND types differ")
        elif all_day:
            next_day = event["DTSTART"].dt + timedelta(days=1)
            end = _as_utc(datetime.combine(next_day, time()), zone)
        else:
            raise ValueError("timed event has no DTEND")
        if end <= start:
            raise ValueError("event end must be after its start")
        busy.append((start, end))
    return busy


def available_slots(
    evidence: list[Evidence], start_iso: str, end_iso: str, timezone: str
) -> list[str]:
    """Return offset-qualified hourly starts fully inside [start, end) and 09–17 M–F.

    Naive ISO bounds, floating calendar times and all-day dates use the target
    IANA timezone. No calendar, unreadable calendars or unsupported scheduling
    constructs raise ValueError rather than suggesting an unverified free time.
    """
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"unknown target timezone: {timezone}") from exc
    start = _as_utc(datetime.fromisoformat(start_iso), zone)
    end = _as_utc(datetime.fromisoformat(end_iso), zone)
    if end <= start:
        raise ValueError("end_iso must be after start_iso")
    calendars = [item for item in evidence if item.kind == "calendar"]
    if not calendars:
        raise ValueError("no calendar evidence in the selected case")
    busy = []
    for item in calendars:
        try:
            if not item.text.strip():
                raise ValueError("unreadable or unsupported calendar file")
            busy.extend(_busy_times(_parse_calendar(item.text), zone))
        except Exception as exc:
            raise ValueError(
                f"Cannot check availability using {item.source}: {exc}"
            ) from exc

    slots = []
    first_day = start.astimezone(zone).date().toordinal()
    last_day = end.astimezone(zone).date().toordinal()
    for ordinal in range(first_day, last_day + 1):
        day = date.fromordinal(ordinal)
        if day.weekday() >= 5:
            continue
        for hour in range(9, 17):
            candidate = _as_utc(datetime.combine(day, time(hour)), zone)
            finish = _as_utc(datetime.combine(day, time(hour + 1)), zone)
            if (
                candidate < start
                or finish > end
                or finish - candidate != timedelta(hours=1)
            ):
                continue
            if not any(
                candidate < busy_end and busy_start < finish
                for busy_start, busy_end in busy
            ):
                slots.append(candidate.astimezone(zone).isoformat())
    return slots
