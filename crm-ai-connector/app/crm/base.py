"""Common interface every CRM client implements, so scoring_service stays CRM-agnostic."""
from abc import ABC, abstractmethod
from typing import List

from app.models import Contact, ScoreResult


class CRMClient(ABC):
    @abstractmethod
    def get_contacts(self) -> List[Contact]:
        """Fetch contacts from the CRM, mapped to the shared Contact model."""

    @abstractmethod
    def update_score(self, contact_id: str, result: ScoreResult) -> None:
        """Write the AI score and summary back to the CRM."""

    @abstractmethod
    def refresh_token(self) -> None:
        """Refresh the stored access token using the stored refresh token."""
