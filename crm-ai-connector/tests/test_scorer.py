"""Tests for the Gemini scorer: valid, invalid, and rate-limited responses."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import errors

from app.ai import scorer
from app.models import Contact

CONTACT = Contact(
    id="1",
    name="Jane Doe",
    email="jane@example.com",
    title="VP of Engineering",
    company="Acme Corp",
    notes="Requested a demo last week",
    source="hubspot",
)


def _fake_response(text: str) -> SimpleNamespace:
    return SimpleNamespace(text=text)


def _rate_limit_error() -> errors.ClientError:
    return errors.ClientError(
        code=429,
        response_json={"error": {"message": "rate limited", "status": "RESOURCE_EXHAUSTED"}},
    )


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """Skip real backoff delays during tests."""
    monkeypatch.setattr(scorer.time, "sleep", lambda _seconds: None)


def _patch_client(monkeypatch, generate_content_mock) -> None:
    fake_client = MagicMock()
    fake_client.models.generate_content = generate_content_mock
    monkeypatch.setattr(scorer, "_client", lambda: fake_client)


def test_valid_response_is_parsed(monkeypatch):
    generate_content = MagicMock(
        return_value=_fake_response('{"score": "Hot", "summary": "Senior exec, requested a demo."}')
    )
    _patch_client(monkeypatch, generate_content)

    result = scorer.score_contact(CONTACT)

    assert result.score == "Hot"
    assert result.summary == "Senior exec, requested a demo."
    generate_content.assert_called_once()


def test_invalid_response_falls_back_after_retries(monkeypatch):
    generate_content = MagicMock(return_value=_fake_response("not valid json"))
    _patch_client(monkeypatch, generate_content)

    result = scorer.score_contact(CONTACT)

    assert result == scorer.FALLBACK_RESULT
    assert generate_content.call_count == scorer.MAX_ATTEMPTS


def test_rate_limit_retries_then_succeeds(monkeypatch):
    generate_content = MagicMock(
        side_effect=[
            _rate_limit_error(),
            _fake_response('{"score": "Warm", "summary": "Mid-level title, some engagement."}'),
        ]
    )
    _patch_client(monkeypatch, generate_content)

    result = scorer.score_contact(CONTACT)

    assert result.score == "Warm"
    assert generate_content.call_count == 2


def test_rate_limit_exhausts_retries_and_falls_back(monkeypatch):
    generate_content = MagicMock(side_effect=[_rate_limit_error() for _ in range(scorer.MAX_ATTEMPTS)])
    _patch_client(monkeypatch, generate_content)

    result = scorer.score_contact(CONTACT)

    assert result == scorer.FALLBACK_RESULT
    assert generate_content.call_count == scorer.MAX_ATTEMPTS
