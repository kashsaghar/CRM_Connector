"""Routes for listing contacts and triggering AI scoring."""
from fastapi import APIRouter, HTTPException

from app.crm import CRMClient, get_client
from app.services.scoring_service import score_all_contacts

router = APIRouter()


def _resolve_client(crm: str) -> CRMClient:
    try:
        return get_client(crm)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/contacts")
def list_contacts(crm: str = "hubspot"):
    client = _resolve_client(crm)
    try:
        return client.get_contacts()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/score")
def score(crm: str = "hubspot", force: bool = False):
    client = _resolve_client(crm)
    try:
        scored = score_all_contacts(client, force=force)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"scored_count": len(scored), "contacts": scored}
