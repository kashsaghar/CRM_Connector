"""Salesforce OAuth flow (Authorization Code + PKCE + client secret) and CRM client.

Salesforce access tokens don't come with an expires_in, so unlike HubSpot we
don't proactively check expiry. Instead every request is retried once after
a refresh if it comes back 401, which is the standard Salesforce pattern.
"""
import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.crm.base import CRMClient
from app.db import get_token, save_token
from app.models import Contact, ScoreResult

API_VERSION = "v59.0"
SCOPES = "api refresh_token"
AI_SUMMARY_MAX_LEN = 1000

SOQL_QUERY = (
    "SELECT Id, FirstName, LastName, Email, Title, Account.Name, Description, "
    "AI_Score__c, AI_Summary__c FROM Contact"
)


def _login_base_url() -> str:
    return settings.salesforce_login_url


def redirect_uri() -> str:
    return f"{settings.redirect_base_url}/callback/salesforce"


def _generate_pkce_pair() -> Tuple[str, str]:
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return code_verifier, code_challenge


def build_authorize_url(state: str, code_challenge: str) -> str:
    params = {
        "response_type": "code",
        "client_id": settings.salesforce_client_id,
        "redirect_uri": redirect_uri(),
        "scope": SCOPES,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{_login_base_url()}/services/oauth2/authorize?{urlencode(params)}"


def start_authorization() -> Tuple[str, str, Optional[str]]:
    """Returns (state, authorize_url, code_verifier) for the connect route to persist."""
    state = secrets.token_urlsafe(32)
    code_verifier, code_challenge = _generate_pkce_pair()
    return state, build_authorize_url(state, code_challenge), code_verifier


def _post_token_request(data: dict) -> dict:
    response = httpx.post(f"{_login_base_url()}/services/oauth2/token", data=data)
    if response.is_error:
        raise RuntimeError(f"Salesforce token request failed ({response.status_code}): {response.text}")
    return response.json()


def exchange_code_for_token(code: str, code_verifier: Optional[str]) -> dict:
    return _post_token_request(
        {
            "grant_type": "authorization_code",
            "client_id": settings.salesforce_client_id,
            "client_secret": settings.salesforce_client_secret,
            "redirect_uri": redirect_uri(),
            "code": code,
            "code_verifier": code_verifier,
        }
    )


def refresh_access_token(refresh_token: str) -> dict:
    return _post_token_request(
        {
            "grant_type": "refresh_token",
            "client_id": settings.salesforce_client_id,
            "client_secret": settings.salesforce_client_secret,
            "refresh_token": refresh_token,
        }
    )


def store_token_response(token_response: dict) -> None:
    # Salesforce doesn't return an expiry; actual expiry is handled reactively
    # via 401-triggered refresh in SalesforceClient, not this placeholder.
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
    save_token(
        crm="salesforce",
        access_token=token_response["access_token"],
        refresh_token=token_response.get("refresh_token"),
        expires_at=expires_at,
        instance_url=token_response.get("instance_url"),
    )


def _row_to_contact(record: dict) -> Contact:
    first = record.get("FirstName") or ""
    last = record.get("LastName") or ""
    name = f"{first} {last}".strip() or record.get("Email") or record["Id"]
    account = record.get("Account") or {}
    return Contact(
        id=record["Id"],
        name=name,
        email=record.get("Email"),
        title=record.get("Title"),
        company=account.get("Name"),
        notes=record.get("Description"),
        source="salesforce",
        ai_score=record.get("AI_Score__c") or None,
        ai_summary=record.get("AI_Summary__c") or None,
    )


class SalesforceClient(CRMClient):
    """Salesforce CRM client backed by the access token stored in SQLite."""

    def __init__(self) -> None:
        row = get_token("salesforce")
        if row is None:
            raise RuntimeError("Salesforce is not connected. Visit /connect/salesforce first.")
        self._access_token: str = row["access_token"]
        self._instance_url: str = row["instance_url"]

    def refresh_token(self) -> None:
        row = get_token("salesforce")
        if row is None or not row["refresh_token"]:
            raise RuntimeError("No Salesforce refresh token available. Reconnect via /connect/salesforce.")
        try:
            token_response = refresh_access_token(row["refresh_token"])
        except RuntimeError as exc:
            raise RuntimeError(
                "Salesforce refresh failed - the session may have expired or been revoked. "
                "Reconnect via /connect/salesforce."
            ) from exc
        store_token_response(token_response)
        self._access_token = token_response["access_token"]
        self._instance_url = token_response.get("instance_url", self._instance_url)

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._access_token}"}

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        response = httpx.request(method, url, headers=self._headers(), **kwargs)
        if response.status_code == 401:
            self.refresh_token()
            response = httpx.request(method, url, headers=self._headers(), **kwargs)
        return response

    def get_contacts(self) -> List[Contact]:
        contacts: List[Contact] = []
        url: Optional[str] = f"{self._instance_url}/services/data/{API_VERSION}/query"
        params: Optional[dict] = {"q": SOQL_QUERY}
        while url:
            response = self._request("GET", url, params=params)
            response.raise_for_status()
            payload = response.json()
            contacts.extend(_row_to_contact(r) for r in payload.get("records", []))
            next_path = payload.get("nextRecordsUrl")
            url = f"{self._instance_url}{next_path}" if next_path else None
            params = None
        return contacts

    def update_score(self, contact_id: str, result: ScoreResult) -> None:
        url = f"{self._instance_url}/services/data/{API_VERSION}/sobjects/Contact/{contact_id}"
        body = {
            "AI_Score__c": result.score,
            "AI_Summary__c": result.summary[:AI_SUMMARY_MAX_LEN],
        }
        response = self._request("PATCH", url, json=body)
        response.raise_for_status()
