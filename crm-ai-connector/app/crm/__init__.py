"""Registry mapping a CRM name to its client implementation."""
from app.crm.base import CRMClient
from app.crm.hubspot import HubSpotClient
from app.crm.salesforce import SalesforceClient

_CLIENTS = {
    "hubspot": HubSpotClient,
    "salesforce": SalesforceClient,
}


def get_client(crm: str) -> CRMClient:
    client_cls = _CLIENTS.get(crm)
    if client_cls is None:
        raise ValueError(f"Unsupported CRM: {crm}")
    return client_cls()
