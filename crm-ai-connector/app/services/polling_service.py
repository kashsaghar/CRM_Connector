"""Background polling fallback for Salesforce.

Periodically re-runs the normal "score unscored contacts" pass, in case the
Apex trigger's webhook callout didn't fire or failed. Only runs when
SALESFORCE_POLLING_ENABLED is set.
"""
import asyncio
import logging

from app.crm import get_client
from app.services.scoring_service import score_all_contacts

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 60


async def run_salesforce_polling_loop() -> None:
    while True:
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
        try:
            client = get_client("salesforce")
            score_all_contacts(client, force=False)
        except Exception:
            logger.exception("Salesforce polling cycle failed")
