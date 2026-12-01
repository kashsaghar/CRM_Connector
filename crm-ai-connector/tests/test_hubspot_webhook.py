"""Tests for HubSpot's v3 webhook signature verification."""
import base64
import hashlib
import hmac
import time

from app.config import settings
from app.crm.hubspot import verify_webhook_signature

METHOD = "POST"
URL = "https://example.ngrok-free.app/webhooks/hubspot"
BODY = '{"objectId": 1, "subscriptionType": "object.creation"}'


def _sign(method: str, url: str, body: str, timestamp: str) -> str:
    source_string = f"{method}{url}{body}{timestamp}"
    digest = hmac.new(
        settings.hubspot_client_secret.encode("utf-8"),
        source_string.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.b64encode(digest).decode("utf-8")


def _now_ms() -> str:
    return str(int(time.time() * 1000))


def test_valid_signature_is_accepted():
    timestamp = _now_ms()
    signature = _sign(METHOD, URL, BODY, timestamp)
    assert verify_webhook_signature(METHOD, URL, BODY, timestamp, signature)


def test_wrong_signature_is_rejected():
    timestamp = _now_ms()
    assert not verify_webhook_signature(METHOD, URL, BODY, timestamp, "not-the-real-signature")


def test_tampered_body_is_rejected():
    timestamp = _now_ms()
    signature = _sign(METHOD, URL, BODY, timestamp)
    tampered_body = '{"objectId": 2, "subscriptionType": "object.creation"}'
    assert not verify_webhook_signature(METHOD, URL, tampered_body, timestamp, signature)


def test_expired_timestamp_is_rejected():
    old_timestamp = str(int((time.time() - 3600) * 1000))  # 1 hour old
    signature = _sign(METHOD, URL, BODY, old_timestamp)
    assert not verify_webhook_signature(METHOD, URL, BODY, old_timestamp, signature)


def test_non_numeric_timestamp_is_rejected():
    signature = _sign(METHOD, URL, BODY, "not-a-timestamp")
    assert not verify_webhook_signature(METHOD, URL, BODY, "not-a-timestamp", signature)
