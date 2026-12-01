"""HubSpot OAuth flow and CRM client (contacts read + score write-back)."""
import base64
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.crm.base import CRMClient
from app.db import get_token, save_token
from app.models import Contact, ScoreResult

AUTHORIZE_URL = "https://app.hubspot.com/oauth/authorize"
TOKEN_URL = "https://api.hubapi.com/oauth/v1/token"
API_BASE = "https://api.hubapi.com"
SCOPES = "crm.objects.contacts.read crm.objects.contacts.write crm.schemas.contacts.write"

CONTACT_PROPERTIES = ["firstname", "lastname", "email", "jobtitle", "company", "message", "ai_score", "ai_summary"]


def redirect_uri() -> str:
    return f"{settings.redirect_base_url}/callback/hubspot"


def build_authorize_url(state: str) -> str:
    params = {
        "client_id": settings.hubspot_client_id,
        "redirect_uri": redirect_uri(),
        "scope": SCOPES,
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def start_authorization() -> Tuple[str, str, Optional[str]]:
    """Returns (state, authorize_url, code_verifier). HubSpot doesn't use PKCE."""
    state = secrets.token_urlsafe(32)
    return state, build_authorize_url(state), None


def _post_token_request(data: dict) -> dict:
    """POST to HubSpot's token endpoint, raising with HubSpot's own error detail on failure."""
    response = httpx.post(TOKEN_URL, data=data)
    if response.is_error:
        raise RuntimeError(f"HubSpot token request failed ({response.status_code}): {response.text}")
    return response.json()


def exchange_code_for_token(code: str) -> dict:
    return _post_token_request(
        {
            "grant_type": "authorization_code",
            "client_id": settings.hubspot_client_id,
            "client_secret": settings.hubspot_client_secret,
            "redirect_uri": redirect_uri(),
            "code": code,
        }
    )


def refresh_access_token(refresh_token: str) -> dict:
    return _post_token_request(
        {
            "grant_type": "refresh_token",
            "client_id": settings.hubspot_client_id,
            "client_secret": settings.hubspot_client_secret,
            "refresh_token": refresh_token,
        }
    )


def store_token_response(token_response: dict) -> None:
    expires_at = (
        datetime.now(timezone.utc) + timedelta(seconds=token_response["expires_in"])
    ).isoformat()
    save_token(
        crm="hubspot",
        access_token=token_response["access_token"],
        refresh_token=token_response.get("refresh_token"),
        expires_at=expires_at,
    )


SIGNATURE_MAX_AGE_SECONDS = 300  # reject requests whose timestamp is older than this (replay protection)


def verify_webhook_signature(
    method: str, url: str, body: str, timestamp_header: str, signature_header: str
) -> bool:
    """Verify a HubSpot v3 webhook signature.

    v3 signs HMAC-SHA256(method + url + body + timestamp) with the app's
    client secret, base64-encoded. The timestamp (ms since epoch) must also
    be recent, to reject replayed requests.
    """
    try:
        timestamp_ms = int(timestamp_header)
    except (TypeError, ValueError):
        return False
    age_seconds = abs(time.time() * 1000 - timestamp_ms) / 1000
    if age_seconds > SIGNATURE_MAX_AGE_SECONDS:
        return False

    source_string = f"{method}{url}{body}{timestamp_header}"
    digest = hmac.new(
        settings.hubspot_client_secret.encode("utf-8"),
        source_string.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    computed_signature = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(computed_signature, signature_header)


def _row_to_contact(row: dict) -> Contact:
    props = row.get("properties", {})
    first = props.get("firstname") or ""
    last = props.get("lastname") or ""
    name = f"{first} {last}".strip() or props.get("email") or row["id"]
    return Contact(
        id=row["id"],
        name=name,
        email=props.get("email"),
        title=props.get("jobtitle"),
        company=props.get("company"),
        notes=props.get("message"),
        source="hubspot",
        ai_score=props.get("ai_score") or None,
        ai_summary=props.get("ai_summary") or None,
    )


class HubSpotClient(CRMClient):
    """HubSpot CRM client backed by the access token stored in SQLite."""

    def __init__(self) -> None:
        self._access_token = self._load_valid_access_token()

    def _load_valid_access_token(self) -> str:
        row = get_token("hubspot")
        if row is None:
            raise RuntimeError("HubSpot is not connected. Visit /connect/hubspot first.")
        expires_at = datetime.fromisoformat(row["expires_at"])
        if datetime.now(timezone.utc) >= expires_at:
            self.refresh_token()
            row = get_token("hubspot")
        return row["access_token"]

    def refresh_token(self) -> None:
        row = get_token("hubspot")
        if row is None or not row["refresh_token"]:
            raise RuntimeError("No HubSpot refresh token available. Reconnect via /connect/hubspot.")
        token_response = refresh_access_token(row["refresh_token"])
        store_token_response(token_response)
        self._access_token = token_response["access_token"]

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._access_token}"}

    def get_contacts(self) -> List[Contact]:
        contacts: List[Contact] = []
        url: Optional[str] = f"{API_BASE}/crm/v3/objects/contacts"
        params: Optional[dict] = {"limit": 100, "properties": ",".join(CONTACT_PROPERTIES)}
        while url:
            response = httpx.get(url, headers=self._headers(), params=params)
            response.raise_for_status()
            payload = response.json()
            contacts.extend(_row_to_contact(r) for r in payload.get("results", []))
            url = payload.get("paging", {}).get("next", {}).get("link")
            params = None  # the "next" link already carries the query params
        return contacts

    def update_score(self, contact_id: str, result: ScoreResult) -> None:
        url = f"{API_BASE}/crm/v3/objects/contacts/{contact_id}"
        body = {"properties": {"ai_score": result.score, "ai_summary": result.summary}}
        response = httpx.patch(url, headers=self._headers(), json=body)
        response.raise_for_status()
