"""OAuth connect/callback routes, dispatched per CRM."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse

from app.crm import hubspot, salesforce
from app.db import pop_oauth_state, save_oauth_state

router = APIRouter()

_START_AUTHORIZATION = {
    "hubspot": hubspot.start_authorization,
    "salesforce": salesforce.start_authorization,
}


@router.get("/connect/{crm}")
def connect(crm: str):
    starter = _START_AUTHORIZATION.get(crm)
    if starter is None:
        raise HTTPException(status_code=404, detail=f"Unsupported CRM: {crm}")
    state, authorize_url, code_verifier = starter()
    save_oauth_state(state, crm, code_verifier=code_verifier)
    return RedirectResponse(authorize_url)


@router.get("/callback/{crm}")
def callback(crm: str, code: str, state: str):
    stored = pop_oauth_state(state)
    if stored is None or stored["crm"] != crm:
        raise HTTPException(status_code=400, detail="Invalid or expired state parameter")

    if crm == "hubspot":
        token_response = hubspot.exchange_code_for_token(code)
        hubspot.store_token_response(token_response)
    elif crm == "salesforce":
        token_response = salesforce.exchange_code_for_token(code, stored["code_verifier"])
        salesforce.store_token_response(token_response)
    else:
        raise HTTPException(status_code=404, detail=f"Unsupported CRM: {crm}")

    return {"status": "connected", "crm": crm}
