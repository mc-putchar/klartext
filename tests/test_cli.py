from klartext import cli
from klartext.evidence import Evidence

LETTER = Evidence("L", "letter", "Ihr Termin zur Einwohnerkarte", "letter.png")


def ready_ocr(monkeypatch):
    monkeypatch.setattr(cli, "check_ocr", lambda: "/bin/tesseract")
    monkeypatch.setattr(cli, "load_case", lambda folder: [LETTER])


def test_doctor_reports_a_stopped_lemonade_and_fails(monkeypatch, capsys):
    ready_ocr(monkeypatch)

    def stopped():
        raise RuntimeError("Lemonade did not answer. Check `lemonade status`.")

    monkeypatch.setattr(cli, "list_local_models", stopped)
    assert cli.main(["doctor"]) == 1
    output = capsys.readouterr().out
    assert "FAIL  Lemonade" in output and "lemonade status" in output


def test_doctor_rejects_a_model_that_is_not_installed(monkeypatch, capsys):
    ready_ocr(monkeypatch)
    monkeypatch.setattr(cli, "list_local_models", lambda: ["Installed-Chat"])
    assert cli.main(["doctor", "--model", "Missing"]) == 1
    assert "Missing is not installed" in capsys.readouterr().out
    assert cli.main(["doctor", "--model", "Installed-Chat"]) == 0


def test_app_launches_streamlit_from_the_project_with_the_chosen_model(monkeypatch):
    calls = []

    def call(command, cwd, env):
        calls.append((command, cwd, env["KLARTEXT_MODEL"]))
        return 0

    monkeypatch.setattr(cli.subprocess, "call", call)
    assert cli.main(["app", "--model", "Installed-Chat", "--port", "8600"]) == 0
    command, cwd, model = calls[0]
    assert command[1:] == [
        "-m",
        "streamlit",
        "run",
        str(cli.ROOT / "app.py"),
        "--server.port",
        "8600",
    ]
    assert cwd == cli.ROOT and model == "Installed-Chat"
