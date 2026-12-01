"""FastAPI app entrypoint and route registration."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.db import init_db
from app.routes import auth, contacts, webhooks
from app.services.polling_service import run_salesforce_polling_loop

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    polling_task: Optional[asyncio.Task] = None
    if settings.salesforce_polling_enabled:
        polling_task = asyncio.create_task(run_salesforce_polling_loop())
    yield
    if polling_task:
        polling_task.cancel()


app = FastAPI(title="CRM AI Connector", lifespan=lifespan)

init_db()

app.include_router(auth.router)
app.include_router(contacts.router)
app.include_router(webhooks.router)


@app.get("/")
def root(request: Request):
    return templates.TemplateResponse(request, "index.html")
