"""Opt-in acceptance run against an installed model and the actual letter pixels."""

import ipaddress
import os
import re
import socket
from pathlib import Path

import pytest

from klartext.analysis import analyze_case
from klartext.evidence import load_case

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "municipal-appointment"


@pytest.mark.skipif(
    not os.getenv("KLARTEXT_TEST_MODEL"),
    reason="requires OCR and a local Lemonade chat model",
)
def test_municipal_case_uses_local_evidence(monkeypatch):
    connect = socket.socket.connect

    def local_connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            host = address[0]
            assert host == "localhost" or ipaddress.ip_address(host).is_loopback, (
                address
            )
        return connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", local_connect)
    evidence = load_case(SAMPLE)
    review = analyze_case(evidence, model=os.environ["KLARTEXT_TEST_MODEL"])
    kinds = {item.id: item.kind for item in evidence}
    for category, required_source in (
        ("request", "letter"),
        ("change", "email"),
        ("conflict", "calendar"),
        ("document", "document"),
    ):
        cited_kinds = {
            kinds[citation.evidence_id]
            for finding in review.findings
            if finding.category == category
            for citation in finding.citations
        }
        assert required_source in cited_kinds, (
            f"{category} should cite {required_source}; saw {cited_kinds}"
        )
    assert "Termin" in review.draft and review.translation
    appointment = " ".join(
        f.text for f in review.findings if f.category == "appointment"
    )
    assert "Hafenstraße 18" in appointment
    assert "10:00" in appointment and "11:00" in appointment
    requests = " ".join(f.text for f in review.findings if f.category == "request")
    assert re.search(r"(15(?:th)?\s+January|January\s+15)", requests, re.IGNORECASE)
