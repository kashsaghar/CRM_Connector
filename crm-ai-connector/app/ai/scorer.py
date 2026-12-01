"""Calls Gemini to score a contact as Hot, Warm, or Cold with a one-line summary."""
import time
from typing import Dict, List

from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.ai import prompts
from app.config import settings
from app.models import Contact, ScoreResult

MODEL_NAME = "gemini-3.8-flash"
MAX_ATTEMPTS = 3
BASE_BACKOFF_SECONDS = 2
BULK_CALL_DELAY_SECONDS = 1.0

FALLBACK_RESULT = ScoreResult(score="Cold", summary="Unable to score automatically; needs manual review.")

_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "score": {"type": "STRING", "enum": ["Hot", "Warm", "Cold"]},
        "summary": {"type": "STRING"},
    },
    "required": ["score", "summary"],
}


def _client() -> genai.Client:
    return genai.Client(api_key=settings.gemini_api_key)


def score_contact(contact: Contact) -> ScoreResult:
    """Score a contact with Gemini, retrying transient failures with backoff.

    Falls back to a safe Cold result instead of raising if Gemini keeps failing.
    """
    client = _client()
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompts.build_prompt(contact),
                config=types.GenerateContentConfig(
                    system_instruction=prompts.SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=_RESPONSE_SCHEMA,
                ),
            )
            return ScoreResult.model_validate_json(response.text)
        except (errors.APIError, ValidationError, ValueError):
            if attempt < MAX_ATTEMPTS - 1:
                time.sleep(BASE_BACKOFF_SECONDS * (2**attempt))
    return FALLBACK_RESULT


def score_contacts_bulk(contacts: List[Contact]) -> Dict[str, ScoreResult]:
    """Score multiple contacts, pausing briefly between calls to respect rate limits."""
    results: Dict[str, ScoreResult] = {}
    for index, contact in enumerate(contacts):
        results[contact.id] = score_contact(contact)
        if index < len(contacts) - 1:
            time.sleep(BULK_CALL_DELAY_SECONDS)
    return results
