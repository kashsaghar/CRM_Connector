"""Prompt template used to score a contact as Hot, Warm, or Cold."""
from app.models import Contact

SYSTEM_INSTRUCTION = (
    "You are a sales lead-scoring assistant. Given a CRM contact's details, "
    "classify them as exactly one of Hot, Warm, or Cold, and give a one-line "
    "summary (max 20 words) explaining why. Hot = strong buying signal or a "
    "senior decision-maker at a relevant company. Warm = some relevant signal "
    "but not clearly ready to buy. Cold = little to no relevant signal."
)


def build_prompt(contact: Contact) -> str:
    """Render the contact's details as the user-turn content for Gemini."""
    lines = [
        f"Name: {contact.name}",
        f"Title: {contact.title or 'unknown'}",
        f"Company: {contact.company or 'unknown'}",
        f"Email: {contact.email or 'unknown'}",
        f"Notes: {contact.notes or 'none'}",
    ]
    return "\n".join(lines)
