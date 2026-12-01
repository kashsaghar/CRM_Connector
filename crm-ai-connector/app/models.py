"""Shared pydantic models used across CRMs and the scorer."""
from typing import Literal, Optional

from pydantic import BaseModel


class Contact(BaseModel):
    id: str
    name: str
    email: Optional[str] = None
    title: Optional[str] = None
    company: Optional[str] = None
    notes: Optional[str] = None
    source: Literal["hubspot", "salesforce"]
    ai_score: Optional[Literal["Hot", "Warm", "Cold"]] = None
    ai_summary: Optional[str] = None


class ScoreResult(BaseModel):
    score: Literal["Hot", "Warm", "Cold"]
    summary: str
