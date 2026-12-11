"""`klartext setup | doctor | app`: provision, check and launch the local review screen."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from .analysis import DEFAULT_MODEL, ENDPOINT, list_local_models
from .evidence import PROJECT_OCR, OCRUnavailableError, check_ocr, load_case

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "examples" / "municipal-appointment"


def _ok(label: str, detail: str = "") -> None:
    print(f"  ok    {label}" + (f": {detail}" if detail else ""))


def _fail(label: str, hint: str) -> None:
    print(f"  FAIL  {label}\n        {hint}")


def _install_ocr() -> bool:
    if shutil.which("micromamba"):
        print(f"Installing Tesseract into {PROJECT_OCR} with micromamba (conda-forge)…")
        env = {
            **os.environ,
            "MAMBA_ROOT_PREFIX": str(PROJECT_OCR.parent / "mamba"),
            "CONDA_PKGS_DIRS": str(PROJECT_OCR.parent / "mamba" / "pkgs"),
        }
        command = ["micromamba", "create", "--yes", "--prefix", str(PROJECT_OCR)]
        return (
            subprocess.call(
                [*command, "--channel", "conda-forge", "tesseract"], env=env
            )
            == 0
        )
    if platform.system() == "Darwin" and shutil.which("brew"):
        print("Installing Tesseract with Homebrew…")
        return subprocess.call(["brew", "install", "tesseract", "tesseract-lang"]) == 0
    print(
        "No supported installer found. Install Tesseract 5 with German and English data:\n"
        "  Ubuntu/Debian: sudo apt install tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng\n"
        "  macOS:         brew install tesseract tesseract-lang\n"
        "  Windows:       a Tesseract 5 installer with German data, then set KLARTEXT_TESSERACT\n"
        "                 to the full path of tesseract.exe"
    )
    return False


def setup(model: str | None) -> int:
    print("1/3  Local OCR")
    try:
        _ok("Tesseract with deu+eng", check_ocr())
    except OCRUnavailableError:
        if not _install_ocr():
            return 1

    print("2/3  Local model")
    try:
        models = list_local_models()
    except RuntimeError as exc:
        _fail("Lemonade server", str(exc))
        print(
            "        Install Lemonade from https://lemonade-server.ai, start it, then rerun setup."
        )
        return 1
    wanted = model or (None if models else DEFAULT_MODEL)
    if not wanted or wanted in models:
        _ok("Installed chat model", wanted or f"{len(models)} available")
    else:
        if not shutil.which("lemonade"):
            _fail(
                "Model download",
                f"Install the Lemonade CLI, then run: lemonade pull {wanted}",
            )
            return 1
        print(f"Downloading {wanted} with Lemonade (one-time, needs internet)…")
        if subprocess.call(["lemonade", "pull", wanted]) != 0:
            return 1

    print("3/3  Checks")
    return doctor(model)


def doctor(model: str | None) -> int:
    failures = 0
    print(f"Klartext checks · {ROOT}")
    try:
        _ok("OCR", check_ocr())
    except OCRUnavailableError as exc:
        failures += 1
        _fail("OCR", str(exc))
    else:
        try:
            letter = next(item for item in load_case(SAMPLE) if item.kind == "letter")
            if "Einwohnerkarte" not in letter.text:
                raise ValueError(
                    "OCR ran but did not read the sample letter correctly."
                )
            _ok("Sample letter OCR", f"{len(letter.text)} characters from letter.png")
        except (OSError, ValueError, RuntimeError, StopIteration) as exc:
            failures += 1
            _fail("Sample letter OCR", str(exc) or "No letter in the sample case.")

    try:
        models = list_local_models()
    except RuntimeError as exc:
        failures += 1
        _fail("Lemonade", str(exc))
    else:
        _ok("Lemonade", ENDPOINT)
        chosen = model or os.environ.get("KLARTEXT_MODEL")
        if not models:
            failures += 1
            _fail(
                "Local chat model",
                f"None installed. Run: uv run klartext setup --model {DEFAULT_MODEL}",
            )
        elif chosen and chosen not in models:
            failures += 1
            _fail(
                "Selected model",
                f"{chosen} is not installed. Installed: {', '.join(models)}",
            )
        else:
            _ok("Local chat models", ", ".join(models))
    print(
        "Ready: uv run klartext app" if not failures else f"{failures} check(s) failed."
    )
    return 1 if failures else 0


def app(port: int, model: str | None) -> int:
    env = dict(os.environ)
    if model:
        env["KLARTEXT_MODEL"] = model
    print(f"Klartext: http://127.0.0.1:{port}  (Ctrl+C to stop)", flush=True)
    command = [sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py")]
    try:
        return subprocess.call(
            [*command, "--server.port", str(port)], cwd=ROOT, env=env
        )
    except KeyboardInterrupt:
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="klartext", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        (
            "setup",
            "Install local OCR, download a model if none is installed, then check",
        ),
        ("doctor", "Check OCR, Lemonade and the installed models"),
        ("app", "Launch the review screen on localhost"),
    ):
        command = commands.add_parser(name, help=text, description=text)
        command.add_argument("--model", help="Lemonade model ID to use or download")
        if name == "app":
            command.add_argument("--port", type=int, default=8501)
    args = parser.parse_args(argv)
    if args.command == "setup":
        return setup(args.model)
    if args.command == "doctor":
        return doctor(args.model)
    return app(args.port, args.model)


if __name__ == "__main__":
    raise SystemExit(main())
