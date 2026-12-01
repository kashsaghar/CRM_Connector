"""Create the ai_score and ai_summary custom contact properties in HubSpot.

Run after connecting HubSpot (visit /connect/hubspot once the app is running):
    python scripts/setup_custom_fields.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

from app.crm.hubspot import API_BASE
from app.db import get_token

PROPERTIES = [
    {
        "name": "ai_score",
        "label": "AI Score",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "contactinformation",
        "options": [
            {"label": "Hot", "value": "Hot"},
            {"label": "Warm", "value": "Warm"},
            {"label": "Cold", "value": "Cold"},
        ],
    },
    {
        "name": "ai_summary",
        "label": "AI Summary",
        "type": "string",
        "fieldType": "text",
        "groupName": "contactinformation",
    },
]


def create_property(access_token: str, definition: dict) -> None:
    url = f"{API_BASE}/crm/v3/properties/contacts"
    response = httpx.post(url, headers={"Authorization": f"Bearer {access_token}"}, json=definition)
    if response.status_code == 409:
        print(f"Property '{definition['name']}' already exists, skipping.")
        return
    response.raise_for_status()
    print(f"Created property '{definition['name']}'.")


def main() -> None:
    row = get_token("hubspot")
    if row is None:
        raise SystemExit("HubSpot is not connected. Run the app and visit /connect/hubspot first.")
    for definition in PROPERTIES:
        create_property(row["access_token"], definition)


if __name__ == "__main__":
    main()
