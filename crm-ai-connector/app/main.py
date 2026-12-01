"""FastAPI app entrypoint and route registration."""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

from app.db import init_db
from app.routes import auth, contacts

app = FastAPI(title="CRM AI Connector")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

init_db()

app.include_router(auth.router)
app.include_router(contacts.router)


@app.get("/")
def root(request: Request):
    return templates.TemplateResponse(request, "index.html")
