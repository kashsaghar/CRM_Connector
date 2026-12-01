"""Create fake test contacts in HubSpot for local development.

Run after connecting HubSpot (visit /connect/hubspot once the app is running):
    python scripts/seed_hubspot.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

from app.crm.hubspot import API_BASE
from app.db import get_token

FAKE_CONTACTS = [
    {"firstname": "Ava", "lastname": "Stone", "email": "ava.stone@example.com", "jobtitle": "VP of Sales", "company": "Northwind Traders"},
    {"firstname": "Ben", "lastname": "Ortiz", "email": "ben.ortiz@example.com", "jobtitle": "IT Manager", "company": "Contoso Ltd"},
    {"firstname": "Carla", "lastname": "Mendes", "email": "carla.mendes@example.com", "jobtitle": "Marketing Director", "company": "Globex Corp"},
    {"firstname": "Derek", "lastname": "Quinn", "email": "derek.quinn@example.com", "jobtitle": "Intern", "company": "Initech"},
    {"firstname": "Elena", "lastname": "Petrov", "email": "elena.petrov@example.com", "jobtitle": "CTO", "company": "Umbrella Inc"},
]


def create_contacts(access_token: str) -> None:
    url = f"{API_BASE}/crm/v3/objects/contacts/batch/create"
    body = {"inputs": [{"properties": props} for props in FAKE_CONTACTS]}
    response = httpx.post(url, headers={"Authorization": f"Bearer {access_token}"}, json=body)
    response.raise_for_status()
    created = response.json().get("results", [])
    print(f"Created {len(created)} contacts.")


def main() -> None:
    row = get_token("hubspot")
    if row is None:
        raise SystemExit("HubSpot is not connected. Run the app and visit /connect/hubspot first.")
    create_contacts(row["access_token"])


if __name__ == "__main__":
    main()
