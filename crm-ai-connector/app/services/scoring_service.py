"""Fetches contacts from a CRM, scores unscored ones with Gemini, and writes results back.

This module only talks to the CRMClient interface, so it never needs to know
whether it's working with HubSpot or Salesforce.
"""
from typing import List

from app.ai import scorer
from app.crm.base import CRMClient
from app.models import Contact


def _score_and_write_back(client: CRMClient, contacts: List[Contact]) -> List[Contact]:
    results = scorer.score_contacts_bulk(contacts)
    scored: List[Contact] = []
    for contact in contacts:
        result = results[contact.id]
        client.update_score(contact.id, result)
        scored.append(contact.model_copy(update={"ai_score": result.score, "ai_summary": result.summary}))
    return scored


def score_all_contacts(client: CRMClient, force: bool = False) -> List[Contact]:
    """Score contacts that need scoring and write the result back to the CRM.

    Contacts that already have an ai_score are skipped unless force is True.
    Returns the contacts that were scored, with their new ai_score/ai_summary.
    """
    contacts = client.get_contacts()
    to_score = [c for c in contacts if force or c.ai_score is None]
    return _score_and_write_back(client, to_score)


def score_contacts_by_id(client: CRMClient, contact_ids: List[str], force: bool = False) -> List[Contact]:
    """Score only the given contact IDs (used by webhooks to score just the new contact).

    Contacts that already have an ai_score are skipped unless force is True.
    """
    wanted = set(contact_ids)
    contacts = [c for c in client.get_contacts() if c.id in wanted]
    to_score = [c for c in contacts if force or c.ai_score is None]
    return _score_and_write_back(client, to_score)
