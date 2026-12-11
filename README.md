# Klartext

**What do they need from me?** Klartext reads a photo of an official letter alongside the files you choose. It explains the request in your language, shows the source passages, and prepares a reply you can edit. The review runs on your computer through [AMD GAIA](https://github.com/amd/gaia) and [Lemonade](https://github.com/lemonade-sdk/lemonade).

The [sample case and answer key](examples/municipal-appointment/EXPECTED.md) are fictional: a municipal letter asks for proof of address, a later email changes the office, and a calendar event overlaps the appointment. A utility bill is a *possible* supporting document. The app doesn't decide whether the office will accept it.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and a running [Lemonade server](https://lemonade-server.ai/). From this directory:

```sh
uv run klartext setup     # installs OCR and a model if missing, then checks everything
uv run klartext app       # opens the review screen at http://127.0.0.1:8501
```

`uv run` creates the Python 3.12 environment on first use. Setup and downloads need internet; after that the sample case runs with only loopback networking.

| Command | What it does |
| --- | --- |
| `uv run klartext setup [--model ID]` | Installs Tesseract with German and English data if it can't find it: into `.tools/ocr` with micromamba, otherwise with Homebrew on macOS. It downloads a chat model through `lemonade pull` only when none is installed or the `--model` you name is missing. The default is `Qwen3-4B-Instruct-2507-GGUF` (about 2.5 GB). It finishes by running `doctor`. |
| `uv run klartext doctor [--model ID]` | Checks OCR by reading the sample letter, then checks Lemonade and the installed local chat models. Each failure includes a fix. The command exits nonzero if a check fails. |
| `uv run klartext app [--model ID] [--port N]` | Launches the localhost review screen. `--model` preselects an installed model. |

If setup cannot install OCR on your system, install it yourself and confirm `tesseract --list-langs` lists `deu` and `eng`:

| Platform | OCR setup |
| --- | --- |
| Ubuntu | `sudo apt install tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng` |
| macOS | `brew install tesseract tesseract-lang` |
| Windows | Install Tesseract 5 with German data, then set `KLARTEXT_TESSERACT` to the full path of `tesseract.exe`. |

| Setting | Purpose |
| --- | --- |
| `KLARTEXT_MODEL` | Model to preselect, same as `--model`. |
| `KLARTEXT_TESSERACT` | Tesseract executable, if it is neither on `PATH` nor in `.tools/ocr`. |
| `LEMONADE_PORT` | Lemonade's port (default 13305). The host is always 127.0.0.1. |
| `LEMONADE_API_KEY` | Sent to Lemonade if your server requires a key. |

Choose a model and backend suited to the assigned AMD machine; no AMD performance figures have been measured.

## Walk through the sample

1. Under **Case sources**, keep **Fictional sample** and select **Read sources**. Compare the letter photo with its extracted text.
2. In the sidebar, check that **Local setup** shows OCR and Lemonade ready, and choose a model.
3. Select **Analyze with local AI**. Expand **Quoted from …** under a finding to see the cited lines. If Klartext asks a question, answer it under **Your clarification**, then analyze again.
4. Under **Reply · DRAFT**, edit the German reply. Its translation is then marked out of date until you select **Update meaning**. Nothing is sent and no event is booked.

## Use your own documents

Choose **Take a photo** to capture the letter with this computer's camera. The browser asks for permission first, and the photo is captured at 1080p. In testing, OCR read the sample letter's dates, reference, and email address at 1080p but not at 720p. Lay the page flat and let it fill the frame. The app only accepts connections from this computer, so a phone can't open it. To use a phone photo, transfer it and choose **Upload a letter**.

Choose **Upload a letter** to select a PNG/JPEG photo or a PDF letter and any related supporting files. Files go to the **local** Streamlit process. Temporary upload copies are discarded after ingestion; extracted text and the review remain in the current session. For a folder you have already organized, choose **My case folder**:

```text
my-case/
  letter.png           # or a JPEG or PDF (including a scanned letter)
  mail/                # related .eml messages
  documents/           # supporting text-based PDFs or .txt files
  calendar/            # exported .ics records
```

Choose only records relevant to this case. For letters, the reader OCRs up to eight PDF pages without a text layer; supporting PDFs need a text layer. The initial OCR profile reads German and English; the **Explain in** field controls the model's output language. A quoted passage helps you verify a finding; it doesn't prove the interpretation is correct. Compare dates, office changes and names with the original. A free slot in a calendar export is a possible time for **you**, not a booking with the office.

Availability checking currently supports one-off events. If an export includes recurrence or an unsupported embedded timezone, Klartext cannot verify openings from it. See the [fixture notes](examples/municipal-appointment/EXPECTED.md#reader-behavior) for the supported calendar subset.

## What's implemented

| Available locally | Integration boundary for later |
| --- | --- |
| OCR of letter photos and scanned PDFs, case-scoped email and calendar exports | Consented live Gmail search and Google Calendar availability |
| GAIA/Lemonade analysis, verified source quotes, calendar conflict check, explanations in your language | Separately confirmed send, calendar write, or directions handoff |
| Editable German reply with its translation, flagged and refreshable after edits | OAuth tokens and provider permissions |

The source and draft review need no Google account. No send/book/map action is exposed. A future directions handoff would disclose the destination to the selected maps provider only after approval.

## Development and presentation

```sh
uv run pytest -q
```

To exercise the actual photo, OCR engine, GAIA, and installed model together, set `KLARTEXT_TEST_MODEL` to that model's ID and run `uv run pytest -q tests/test_local_case.py`. This opt-in check requires each finding to cite the right kind of source, the current appointment to use the new office and the letter's time, and the reply to include a translation. Inspect the passages and draft before presenting a screenshot.

The complete sample passed on an Apple M4 Pro with an installed Qwen3.5 9B GGUF model served by Lemonade. The acceptance test restricted Python socket connections to loopback. AMD hardware and the default 4B model have not been validated.

- [`app.py`](app.py): localhost Streamlit intake and review.
- [`src/klartext/`](src/klartext/): evidence extraction, case analysis, read-only connector contracts, and the `klartext` command.
- [`docs/implementation.md`](docs/implementation.md): implementation stages, acceptance checks, local/cloud boundary, and approved-action design.
- [`docs/pitch.md`](docs/pitch.md): two-minute spoken script and directions for three static slides. No live demo required.
