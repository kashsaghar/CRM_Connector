"""Loads app configuration from environment variables / .env."""
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()

# Anchored to the project root so the DB file is always the same physical
# file regardless of the working directory a shell happens to launch from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = str(PROJECT_ROOT / "data" / "tokens.db")


class Settings(BaseModel):
    hubspot_client_id: str = ""
    hubspot_client_secret: str = ""
    salesforce_client_id: str = ""
    salesforce_client_secret: str = ""
    salesforce_login_url: str = "https://login.salesforce.com"
    redirect_base_url: str = "http://localhost:8000"
    gemini_api_key: str = ""
    webhook_secret: str = ""
    db_path: str = DEFAULT_DB_PATH
    salesforce_polling_enabled: bool = False


def _load_settings() -> Settings:
    return Settings(
        hubspot_client_id=os.getenv("HUBSPOT_CLIENT_ID", ""),
        hubspot_client_secret=os.getenv("HUBSPOT_CLIENT_SECRET", ""),
        salesforce_client_id=os.getenv("SALESFORCE_CLIENT_ID", ""),
        salesforce_client_secret=os.getenv("SALESFORCE_CLIENT_SECRET", ""),
        salesforce_login_url=os.getenv("SALESFORCE_LOGIN_URL", "https://login.salesforce.com"),
        redirect_base_url=os.getenv("REDIRECT_BASE_URL", "http://localhost:8000"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        webhook_secret=os.getenv("WEBHOOK_SECRET", ""),
        db_path=os.getenv("DB_PATH", DEFAULT_DB_PATH),
        salesforce_polling_enabled=os.getenv("SALESFORCE_POLLING_ENABLED", "false").lower() == "true",
    )


settings = _load_settings()
