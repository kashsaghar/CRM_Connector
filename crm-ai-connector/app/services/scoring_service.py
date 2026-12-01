"""Fetches contacts from a CRM, scores unscored ones with Gemini, and writes results back.

This module only talks to the CRMClient interface, so it never needs to know
whether it's working with HubSpot or Salesforce.
"""
from typing import List

from app.ai import scorer
from app.crm.base import CRMClient
from app.models import Contact


def score_all_contacts(client: CRMClient, force: bool = False) -> List[Contact]:
    """Score contacts that need scoring and write the result back to the CRM.

    Contacts that already have an ai_score are skipped unless force is True.
    Returns the contacts that were scored, with their new ai_score/ai_summary.
    """
    contacts = client.get_contacts()
    to_score = [c for c in contacts if force or c.ai_score is None]

    results = scorer.score_contacts_bulk(to_score)

    scored: List[Contact] = []
    for contact in to_score:
        result = results[contact.id]
        client.update_score(contact.id, result)
        scored.append(contact.model_copy(update={"ai_score": result.score, "ai_summary": result.summary}))
    return scored
