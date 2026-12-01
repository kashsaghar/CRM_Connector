"""Webhook endpoints: score a contact as soon as it's created in either CRM."""
import hmac
import logging

from fastapi import APIRouter, HTTPException, Request

from app.config import settings
from app.crm import get_client
from app.crm.hubspot import verify_webhook_signature
from app.services.scoring_service import score_contacts_by_id

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/webhooks/hubspot")
async def hubspot_webhook(request: Request):
    body_bytes = await request.body()
    signature = request.headers.get("X-HubSpot-Signature-v3")
    timestamp = request.headers.get("X-HubSpot-Request-Timestamp")
    if not signature or not timestamp:
        raise HTTPException(status_code=401, detail="Missing signature headers")

    if not verify_webhook_signature(
        method=request.method,
        url=str(request.url),
        body=body_bytes.decode("utf-8"),
        timestamp_header=timestamp,
        signature_header=signature,
    ):
        raise HTTPException(status_code=401, detail="Invalid signature")

    events = await request.json()
    contact_ids = [
        str(event["objectId"]) for event in events if event.get("subscriptionType") == "object.creation"
    ]
    if not contact_ids:
        return {"status": "ignored", "reason": "no contact creation events"}

    try:
        client = get_client("hubspot")
        scored = score_contacts_by_id(client, contact_ids)
    except (ValueError, RuntimeError) as exc:
        logger.exception("HubSpot webhook scoring failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"status": "accepted", "scored_count": len(scored)}


@router.post("/webhooks/salesforce")
async def salesforce_webhook(request: Request):
    shared_secret = request.headers.get("X-Webhook-Secret")
    if not shared_secret or not hmac.compare_digest(shared_secret, settings.webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook secret")

    payload = await request.json()
    contact_ids = [str(cid) for cid in payload.get("contactIds", [])]
    if not contact_ids:
        return {"status": "ignored", "reason": "no contact ids in payload"}

    try:
        client = get_client("salesforce")
        scored = score_contacts_by_id(client, contact_ids)
    except (ValueError, RuntimeError) as exc:
        logger.exception("Salesforce webhook scoring failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"status": "accepted", "scored_count": len(scored)}
