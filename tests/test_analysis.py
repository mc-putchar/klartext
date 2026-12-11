import json

import httpx
import pytest

from klartext import analysis
from klartext.analysis import CaseReview, Citation, Finding, analyze_case
from klartext.evidence import Evidence

LETTER = Evidence("L", "letter", "Bitte den\nAusweis mitbringen.", "letter.pdf", 1)


def test_quote_validation_uses_the_named_source_and_normalizes_whitespace():
    citation = Citation(evidence_id="L", quote="den  Ausweis")
    review = CaseReview(
        findings=[Finding(category="request", text="Bring ID.", citations=[citation])],
        draft="",
        next_action="Find ID.",
    )
    review.validate_sources({"L": LETTER})
    citation.evidence_id = "other"
    with pytest.raises(ValueError, match="cited evidence"):
        review.validate_sources({"L": LETTER})
    citation.evidence_id = "L"
    citation.quote = "nicht mitbringen"
    with pytest.raises(ValueError, match="quote"):
        review.validate_sources({"L": LETTER})


@pytest.mark.parametrize(
    ("category", "text", "valid"),
    [
        ("question", "Which ID do you have?", True),
        ("question", "You already have ID.", False),
        ("request", "Bring ID.", False),
    ],
)
def test_only_an_open_question_can_omit_citations(category, text, valid):
    review = CaseReview(
        findings=[Finding(category=category, text=text, citations=[])],
        draft="",
        next_action="Review.",
    )
    if valid:
        review.validate_sources({})
    else:
        with pytest.raises(ValueError):
            review.validate_sources({})


@pytest.mark.parametrize(
    ("recipe", "downloaded"),
    [
        ("cloud", True),
        ("collection.router", True),
        ("llamacpp", False),
    ],
)
def test_unsafe_model_never_receives_evidence(recipe, downloaded):
    def server(request):
        assert request.method == "GET"
        assert request.url.path == "/api/v1/models"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "chosen",
                        "recipe": recipe,
                        "downloaded": downloaded,
                        "labels": ["chat"],
                    }
                ]
            },
        )

    with (
        httpx.Client(
            base_url=analysis.ENDPOINT, transport=httpx.MockTransport(server)
        ) as http,
        pytest.raises(ValueError, match="installed local chat model"),
    ):
        analysis._LocalLemonade(http).chat(
            [{"role": "user", "content": LETTER.text}], "chosen"
        )


def test_ungrounded_model_output_is_retried_then_rejected(monkeypatch):
    completions = []

    def server(request):
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "chosen",
                            "recipe": "llamacpp",
                            "downloaded": True,
                            "labels": ["chat"],
                        }
                    ]
                },
            )
        body = json.loads(request.content)
        completions.append(body)
        if len(completions) == 1:
            assert [x["function"]["name"] for x in body["tools"]] == ["inspect_case"]
            msg = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "type": "function",
                        "id": "c1",
                        "function": {"name": "inspect_case", "arguments": "{}"},
                    }
                ],
            }
        else:
            assert any(
                m["role"] == "tool" and m["tool_call_id"] == "c1"
                for m in body["messages"]
            )
            assert "tools" not in body
            msg = {
                "role": "assistant",
                "content": json.dumps(
                    {
                        "findings": [
                            {
                                "category": "request",
                                "text": "Pay a fee.",
                                "lines": [999],
                            }
                        ],
                        "reply_original": "Pay now",
                        "reply_translation": "",
                        "next_action": "Pay.",
                    }
                ),
            }
        return httpx.Response(200, json={"choices": [{"message": msg}]})

    client_class = httpx.Client

    def local_client(**kwargs):
        assert kwargs["base_url"] == analysis.ENDPOINT
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        return client_class(transport=httpx.MockTransport(server), **kwargs)

    monkeypatch.setattr(analysis.httpx, "Client", local_client)
    with pytest.raises(ValueError, match="source-grounded"):
        analyze_case([LETTER], "chosen")
    assert len(completions) == 3


def test_connection_failure_suggests_checking_local_lemonade():
    def stopped(request):
        raise httpx.ConnectError("refused", request=request)

    with (
        httpx.Client(
            base_url=analysis.ENDPOINT, transport=httpx.MockTransport(stopped)
        ) as http,
        pytest.raises(RuntimeError, match="lemonade status"),
    ):
        analysis._local_models(http)


def test_calendar_point_conflict_respects_half_open_bounds_and_offsets():
    calendar = Evidence(
        "C",
        "calendar",
        """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//test//EN
BEGIN:VEVENT
UID:x
DTSTART:20270119T090000Z
DTEND:20270119T100000Z
END:VEVENT
END:VCALENDAR""",
        "events.ics",
    )
    check = analysis._calendar_check
    assert check([calendar], "2027-01-19T10:00", "", "Europe/Berlin")[
        "overlapping_calendars"
    ] == ["C"]
    assert not check([calendar], "2027-01-19T11:00", "", "Europe/Berlin")[
        "overlapping_calendars"
    ]
    assert not check(
        [calendar], "2027-01-19T09:00", "2027-01-19T10:00", "Europe/Berlin"
    )["overlapping_calendars"]
