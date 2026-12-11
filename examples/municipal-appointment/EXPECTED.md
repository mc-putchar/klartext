# Municipal appointment · fictional case

All names, addresses, reference numbers and correspondence are invented. The
selected case folder is `examples/municipal-appointment`. Only its `letter.*`
and direct files inside `mail/`, `documents/`, and `calendar/` are evidence.
This answer key and the generator are outside those paths.

| Finding | Evidence |
| --- | --- |
| Applicant: Mara Neumann. Case `LH-2027-0142`: application for an Einwohnerkarte. | `letter.png`, p. 1 |
| Appointment: **Tuesday 19 January 2027, 10:00–11:00**, local time in Lindenhafen (Europe/Berlin). | `letter.png`, p. 1 |
| **Bürgerhaus Nord, Hafenstraße 18, 27499 Lindenhafen** replaces Bürgerservice, Rathausplatz 1. The email of 14 January cites the letter of 8 January and its case number. It changes only the appointment location. | `mail/anschrift.eml`; `letter.png`, p. 1 |
| Confirm by email to `termine@lindenhafen.example` by **Friday 15 January 2027**. No evidence that confirmation was sent. | `letter.png`, p. 1; `mail/anschrift.eml` |
| Bring a valid original identity card or passport. No ID document is in this case; possession and validity are unknown. | `letter.png`, p. 1 |
| Bring proof of residence no older than three months. An electricity bill with the applicant's name and home address is expressly accepted. The bill dated **5 January 2027**, for Mara Neumann at **Birkenweg 7, 27499 Lindenhafen**, is a plausible match. This is the home address, not the appointment location. | `documents/stromrechnung.pdf`, p. 1; `letter.png`, p. 1 |
| Conflict: “Teamrunde am Standort West”, **09:30–11:30** on 19 January, overlaps the entire appointment. Free one-hour starts on that day: **12:00, 13:00, 14:00, 15:00, 16:00** (UTC+01:00). These are personal calendar openings, not offers from the municipality. | `calendar/persoenlich.ics` |

## Reader behavior

- The reader runs `tesseract ... -l deu+eng` on images and `pypdf` on PDFs,
  one record per page. For **letters**, pages with no readable text layer
  are rendered locally with `pypdfium2` and OCR'd (up to eight such pages,
  200 dpi, at most 2800 px per side). Supporting PDFs are text-only. An
  empty `Evidence.text` flags that specific source or page; missing OCR tools
  or language data raise `OCRUnavailableError` with setup guidance.
- `.eml` evidence includes decoded headers and the plain-text body (or text
  from the HTML body). Attachments aren't extracted. `.txt` and `.ics` use UTF-8.
- Slot search uses `[start, end)` and top-of-hour starts from 09:00 through
  16:00 on weekdays in the requested timezone. A one-minute overlap blocks
  the hour. One-off events with UTC, IANA-zone or floating times and all-day
  dates are supported. An absent or unreadable calendar, recurrence, embedded
  `VTIMEZONE`, `VFREEBUSY`, timed events without `DTEND`, or `DURATION`
  raises `ValueError`. A valid empty calendar has no busy events.

## Reproduce the binary evidence

The PNG contains pixels only; the PDF contains selectable German text. Both
are included fixtures; rendering is unnecessary to load the case. To rebuild
them with the generator's declared Pillow and ReportLab dependencies and
ReportLab's bundled Vera fonts, run from this directory:

```sh
uv run --no-project generate_fixtures.py
```
