from pathlib import Path

from streamlit.testing.v1 import AppTest

from klartext.analysis import CaseReview
from klartext.evidence import Evidence

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_editing_and_switching_cases_never_reuses_an_old_draft(monkeypatch):
    letter = Evidence(
        id="L1", kind="letter", text="Bitte antworten.", source="letter.txt", page=None
    )
    review = CaseReview(
        findings=[
            {
                "category": "request",
                "text": "Please reply.",
                "citations": [{"evidence_id": "L1", "quote": "Bitte antworten."}],
            }
        ],
        next_action="Review the reply.",
        draft="Vielen Dank für Ihr Schreiben.",
        translation="Thank you for your letter.",
    )
    translated = []
    monkeypatch.setattr("klartext.evidence.load_case", lambda folder: [letter])
    monkeypatch.setattr("klartext.evidence.check_ocr", lambda: "tesseract")
    monkeypatch.setattr(
        "klartext.analysis.list_local_models", lambda: ["Installed-Chat"]
    )
    monkeypatch.setattr(
        "klartext.analysis.analyze_case", lambda evidence, model, language: review
    )

    def translate(text, model, language):
        translated.append((text, model, language))
        return "Edited meaning."

    monkeypatch.setattr("klartext.analysis.translate_draft", translate)
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    next(b for b in app.button if b.label == "Read sources").click().run()
    next(
        button for button in app.button if button.label == "Analyze with local AI"
    ).click().run()
    assert app.text_area(key="reply_text").value == review.draft
    assert "Thank you for your letter." in [text.value for text in app.text]
    assert not app.warning

    app.text_area(key="reply_text").set_value("Mein geänderter Entwurf").run()
    assert any("out of date" in warning.value for warning in app.warning)
    next(
        button for button in app.button if button.label == "Update meaning"
    ).click().run()
    assert translated == [("Mein geänderter Entwurf", "Installed-Chat", "English")]
    assert "Edited meaning." in [text.value for text in app.text]
    assert not app.warning

    app.radio[0].set_value("Take a photo").run()
    next(b for b in app.button if b.label == "Read sources").click().run()
    assert any("Take a photo of the letter" in error.value for error in app.error)

    app.radio[0].set_value("My case folder").run()
    next(b for b in app.button if b.label == "Read sources").click().run()
    assert not app.text_area
    assert any("Enter the path" in error.value for error in app.error)
    assert not app.exception
