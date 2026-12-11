import os
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

from klartext.analysis import (
    DEFAULT_MODEL,
    CaseReview,
    analyze_case,
    list_local_models,
    translate_draft,
)
from klartext.evidence import Evidence, OCRUnavailableError, check_ocr, load_case

SAMPLE = Path(__file__).resolve().parent / "examples" / "municipal-appointment"
CATEGORY_LABELS = {
    "request": "What they need",
    "appointment": "Appointment",
    "change": "What changed",
    "document": "Possible supporting document",
    "conflict": "Calendar conflict",
    "question": "Please clarify",
}


def read_folder(folder: Path) -> tuple[list[Evidence], bytes | None]:
    folder = folder.expanduser().resolve(strict=True)
    evidence = load_case(folder)
    for item in evidence:
        if item.kind == "letter":
            source = folder / item.source
            if (
                not source.is_symlink()
                and source.is_file()
                and source.suffix.lower()
                in {
                    ".png",
                    ".jpg",
                    ".jpeg",
                }
            ):
                return evidence, source.read_bytes()
    return evidence, None


def read_uploads(
    letter, documents, mail, calendars
) -> tuple[list[Evidence], bytes | None]:
    if letter is None:
        raise ValueError("Take a photo of the letter or select a file first.")
    with TemporaryDirectory(prefix="klartext-") as work:
        folder = Path(work)
        (folder / f"letter{Path(letter.name).suffix.lower()}").write_bytes(
            letter.getbuffer()
        )
        for group, uploads in (
            ("documents", documents),
            ("mail", mail),
            ("calendar", calendars),
        ):
            target = folder / group
            target.mkdir()
            for index, upload in enumerate(uploads, start=1):
                name = Path(upload.name.replace("\\", "/")).name
                (target / f"{index}-{name}").write_bytes(upload.getbuffer())
        return read_folder(folder)


def show_sources(evidence: list[Evidence], photo: bytes | None) -> None:
    st.subheader("Original sources")
    if photo:
        try:
            st.image(photo, caption="Letter as received")
        except (OSError, ValueError):
            st.warning(
                "The image preview is unreadable. Try another photo of the letter."
            )
    for item in evidence:
        page = f" · p. {item.page}" if item.page is not None else ""
        with st.expander(f"{item.source}{page}"):
            if item.text.strip():
                st.text(item.text)
            else:
                st.warning(
                    "Could not read this source. Try a clearer photo or a text-based export."
                )


def show_draft(review: CaseReview, model: str | None, language: str) -> None:
    st.subheader("Reply · DRAFT")
    original, meaning = st.columns(2)
    with original:
        reply = st.text_area(
            "DRAFT to the office · edit before using", key="reply_text", height=260
        )
    with meaning:
        st.markdown(f"**DRAFT meaning · {st.session_state.translation_language}**")
        current = reply.strip() == st.session_state.translated_from.strip()
        if st.session_state.translation:
            st.text(st.session_state.translation)
        elif current:
            st.caption("The draft is already in the requested language.")
        if not current:
            st.warning(
                "You edited the draft. This meaning is out of date until updated."
            )
            if st.button("Update meaning", disabled=not (model and reply.strip())):
                try:
                    with st.spinner("Translating locally…"):
                        translation = translate_draft(reply, model, language)
                except (OSError, ValueError, RuntimeError) as exc:
                    st.error(str(exc))
                else:
                    st.session_state.update(
                        translation=translation,
                        translated_from=reply,
                        translation_language=language,
                    )
                    st.rerun()
    st.caption(
        "Only visible in this local session. No message is sent and no event is booked."
    )


def show_review(review: CaseReview, evidence: list[Evidence]) -> None:
    sources = {item.id: item for item in evidence}
    for finding in review.findings:
        st.markdown(f"**{CATEGORY_LABELS[finding.category]}**")
        st.text(finding.text)
        quotes: dict[str, list[str]] = {}
        for citation in finding.citations:
            quotes.setdefault(citation.evidence_id, []).append(citation.quote)
        for evidence_id, lines in quotes.items():
            item = sources[evidence_id]
            page = f" · p. {item.page}" if item.page is not None else ""
            with st.expander(f"Quoted from {item.source}{page}"):
                st.text("\n".join(lines))

    st.subheader("Next action")
    st.text(review.next_action)


def main() -> None:
    st.set_page_config(
        page_title="Klartext",
        page_icon="✉️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.title("Klartext")
    st.write(
        "What do they need from me? Read a letter alongside the records that give it context."
    )

    with st.container(border=True):
        mode = st.radio(
            "Case sources",
            ["Fictional sample", "Take a photo", "Upload a letter", "My case folder"],
            horizontal=True,
        )
        if mode == "My case folder":
            folder = st.text_input("Local case folder", placeholder="/path/to/my-case")
        elif mode in ("Take a photo", "Upload a letter"):
            if mode == "Take a photo":
                st.caption(
                    "Your browser asks for camera access; the photo stays on this computer. "
                    "Lay the letter flat in good light and fill the frame with the page. "
                    "Without a camera, choose Upload a letter."
                )
                letter = st.camera_input(
                    "Photograph the letter", resolution="1080p", key="camera_letter"
                )
            else:
                letter = st.file_uploader(
                    "Letter photo or PDF", type=["png", "jpg", "jpeg", "pdf"]
                )
            documents = st.file_uploader(
                "Supporting documents", type=["pdf", "txt"], accept_multiple_files=True
            )
            mail = st.file_uploader(
                "Related email exports", type=["eml"], accept_multiple_files=True
            )
            calendars = st.file_uploader(
                "Calendar exports", type=["ics"], accept_multiple_files=True
            )
        if st.button("Read sources", type="primary"):
            for key in (
                "evidence",
                "photo",
                "case_label",
                "review",
                "reply_text",
                "clarification",
                "review_sources",
                "translation",
                "translated_from",
                "translation_language",
            ):
                st.session_state.pop(key, None)
            try:
                with st.spinner("Reading files and running local OCR…"):
                    if mode in ("Take a photo", "Upload a letter"):
                        evidence, photo = read_uploads(
                            letter, documents, mail, calendars
                        )
                        label = (
                            "Camera photo" if mode == "Take a photo" else letter.name
                        )
                    elif mode == "My case folder":
                        if not folder.strip():
                            raise ValueError("Enter the path to a local case folder.")
                        evidence, photo = read_folder(Path(folder))
                        label = Path(folder).name
                    else:
                        evidence, photo = read_folder(SAMPLE)
                        label = "Fictional municipal appointment"
                    if not any(item.kind == "letter" for item in evidence):
                        raise ValueError(
                            "No letter found. Use a supported letter file in the case folder."
                        )
                    st.session_state.update(
                        evidence=evidence, photo=photo, case_label=label
                    )
            except (OSError, ValueError, RuntimeError) as exc:
                st.error(str(exc))

    with st.sidebar:
        st.subheader("Local setup")
        recheck = st.button("Recheck setup")
        if recheck or "local_models" not in st.session_state:
            try:
                check_ocr()
                st.session_state.ocr_error = None
            except OCRUnavailableError as exc:
                st.session_state.ocr_error = str(exc)
            try:
                st.session_state.local_models = list_local_models()
                st.session_state.pop("model_error", None)
            except RuntimeError as exc:
                st.session_state.local_models = []
                st.session_state.model_error = str(exc)
        ocr_error = st.session_state.ocr_error
        st.markdown(
            ("✅" if not ocr_error else "❌")
            + " OCR (Tesseract, German + English)  \n"
            + ("✅" if "model_error" not in st.session_state else "❌")
            + " Lemonade on this computer"
        )
        if ocr_error:
            st.caption(ocr_error)
        models = st.session_state.local_models
        preferred = os.getenv("KLARTEXT_MODEL") or DEFAULT_MODEL
        default = 0 if len(models) == 1 else None
        if preferred in models:
            default = models.index(preferred)
        model = st.selectbox(
            "Local Lemonade chat model",
            models,
            index=default,
            placeholder="Choose a model"
            if models
            else "No installed local chat models",
        )
        if "model_error" in st.session_state:
            st.caption(st.session_state.model_error)
        elif not models:
            st.caption(
                "Install a local tool-calling chat model (`uv run klartext setup`), "
                "then select Recheck setup."
            )
        language = st.text_input("Explain in", value="English")
        st.caption(
            "Local exports only. Gmail and Google Calendar are planned connectors."
        )

    if "evidence" not in st.session_state:
        st.info("Choose your sources above and select Read sources to begin.")
        return

    evidence = st.session_state.evidence
    st.caption(f"Current case: {st.session_state.case_label}")
    originals, findings = st.columns([1, 1.2])
    with originals:
        show_sources(evidence, st.session_state.photo)
    with findings:
        st.subheader("What they need from you")
        if not any(item.kind == "letter" and item.text.strip() for item in evidence):
            st.warning(
                "The letter has no readable text. Select a clearer photo and read the sources again."
            )
            return
        clarification = st.text_input(
            "Your clarification (optional)",
            key="clarification",
            placeholder="Answer a follow-up question, then analyze again.",
        )
        if not model:
            st.caption(
                "Analysis needs a local chat model. Open the sidebar (») and see **Local setup**."
            )
        if st.button(
            "Analyze with local AI", disabled=not (model and language.strip())
        ):
            st.session_state.pop("review", None)
            st.session_state.pop("reply_text", None)
            try:
                with st.spinner(
                    "Checking the selected sources with GAIA and Lemonade…"
                ):
                    sources = list(evidence)
                    if clarification.strip():
                        sources.append(
                            Evidence(
                                id="user-clarification",
                                kind="document",
                                source="Your clarification",
                                page=None,
                                text=clarification.strip(),
                            )
                        )
                    review = analyze_case(
                        sources, model=model, language=language.strip()
                    )
                    st.session_state.update(
                        review=review,
                        review_sources=sources,
                        reply_text=review.draft,
                        translated_from=review.draft,
                        translation=review.translation,
                        translation_language=language.strip(),
                    )
            except (OSError, ValueError, RuntimeError) as exc:
                st.error(str(exc))
        if "review" in st.session_state:
            show_review(st.session_state.review, st.session_state.review_sources)
        else:
            st.caption(
                "Read the original alongside the assistant’s findings and cited passages."
            )
    if "review" in st.session_state and st.session_state.review.draft:
        st.divider()
        show_draft(st.session_state.review, model, language.strip())


if __name__ == "__main__":
    main()
