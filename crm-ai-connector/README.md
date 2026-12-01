# crm-ai-connector

Connects to HubSpot and Salesforce via OAuth, pulls contacts, scores each one with Gemini (Hot, Warm, or Cold, plus a one-line summary), and writes the result back to a custom field on the contact in the CRM. A webhook (HubSpot) and an Apex trigger + polling fallback (Salesforce) score new contacts automatically as they're created.

## What it does

- Connects to a HubSpot and/or Salesforce account via OAuth (PKCE + client secret for Salesforce)
- Fetches contacts from either CRM into one shared `Contact` model
- Scores each contact with Gemini, using a JSON schema that restricts the score to `Hot`, `Warm`, or `Cold`, plus a one-line summary
- Writes the score and summary back to the CRM (`ai_score`/`ai_summary` properties on HubSpot, `AI_Score__c`/`AI_Summary__c` fields on Salesforce)
- Skips contacts that already have a score unless you force a re-score
- Scores new contacts automatically: a HubSpot webhook on contact creation, and a Salesforce Apex trigger + optional polling fallback
- A plain Jinja2 page to connect each CRM, view contacts, and trigger scoring manually

## Tools used

Python 3.11+, FastAPI, httpx, the `google-genai` SDK (Gemini), pydantic, SQLite (stdlib `sqlite3`) for OAuth token storage, python-dotenv, pytest, Jinja2 for the UI, uvicorn to run it.

## Architecture

See [`docs/architecture.md`](docs/architecture.md) for a Mermaid diagram and a walk-through of the OAuth, scoring, and webhook flows.

## Setup

### 1. Install dependencies

```
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

### 2. HubSpot

This project's HubSpot app is a CLI-managed developer project (`hubspot-app/`), not a classic UI-created app.

1. Create a HubSpot developer test account.
2. In `hubspot-app/src/app/app-hsmeta.json`, the app is already configured as an OAuth app with redirect URL `http://localhost:8000/callback/hubspot` and scopes `crm.objects.contacts.read`, `crm.objects.contacts.write`, `crm.schemas.contacts.write`.
3. From `hubspot-app/`, run `hs project upload` to build and install the app on your test account.
4. Copy the app's Client ID and Client secret into `.env` as `HUBSPOT_CLIENT_ID` / `HUBSPOT_CLIENT_SECRET`.
5. Start the app (see "Run" below) and visit `http://localhost:8000/connect/hubspot` to authorize it against your test account.
6. Run `python scripts/setup_custom_fields.py` to create the `ai_score` and `ai_summary` contact properties via the API.
7. Optionally run `python scripts/seed_hubspot.py` to create a few fake test contacts.

### 3. Salesforce

1. Sign up for a Salesforce Developer Edition org.
2. In Setup → Object Manager → Contact → Fields & Relationships, create two custom fields: `AI_Score__c` (Text) and `AI_Summary__c` (Text Area, Long).
3. In Setup → App Manager, create an External Client App with OAuth enabled: callback URL `http://localhost:8000/callback/salesforce`, scopes `api` and `refresh_token`, and both "Require Proof Key for Code Exchange (PKCE)" and "Require Secret for Web Server Flow" checked.
4. Copy the Consumer Key/Secret into `.env` as `SALESFORCE_CLIENT_ID` / `SALESFORCE_CLIENT_SECRET`. If your org's login needs a specific domain, set `SALESFORCE_LOGIN_URL` too (defaults to `https://login.salesforce.com`).
5. Add a few fake contacts (e.g. via the Data Import Wizard).
6. Start the app and visit `http://localhost:8000/connect/salesforce` to authorize it.

### 4. Gemini

Get an API key from Google AI Studio and put it in `.env` as `GEMINI_API_KEY`.

### 5. Fill in `.env`

Copy `.env.example` to `.env` and fill in the values above. `.env` and `*.db` are gitignored - never commit them.

### 6. Run

```
uvicorn app.main:app --reload
```

Visit `http://localhost:8000`.

### 7. Expose with ngrok and register webhooks

Webhooks need a public URL; OAuth does not - `REDIRECT_BASE_URL` in `.env` stays `http://localhost:8000` because the OAuth redirect URIs registered with HubSpot and Salesforce are `localhost` ones, and the browser-based consent flow runs locally. Only the two webhook target URLs below need the public ngrok URL.

1. `ngrok http 8000`, copy the `https://...ngrok-free.app` (or similar) URL it gives you.
2. **HubSpot**: create `hubspot-app/src/app/webhooks/webhooks-hsmeta.json`:
   ```json
   {
     "uid": "webhooks",
     "type": "webhooks",
     "config": {
       "settings": {
         "targetUrl": "https://YOUR-NGROK-URL/webhooks/hubspot",
         "maxConcurrentRequests": 10
       },
       "subscriptions": {
         "crmObjects": [
           { "subscriptionType": "object.creation", "objectType": "contact", "active": true }
         ],
         "legacyCrmObjects": [],
         "hubEvents": []
       }
     }
   }
   ```
   Then `hs project upload` from `hubspot-app/`.
3. **Salesforce**: add the ngrok origin (no path) to Setup → Remote Site Settings, then paste `salesforce/ContactScoreTrigger.apex`'s two blocks into Setup → Apex Classes (`ContactScoreCallout`) and Setup → Apex Triggers (`ContactScoreTrigger`), filling in the real `WEBHOOK_URL` and a `WEBHOOK_SECRET` that matches `.env`.
4. Optionally set `SALESFORCE_POLLING_ENABLED=true` in `.env` to also poll every 60 seconds as a fallback in case the Apex callout doesn't fire.

Note that on ngrok's free tier the URL changes every restart, so both the HubSpot `targetUrl` and the Salesforce `WEBHOOK_URL`/Remote Site Setting need updating (and HubSpot re-uploading) whenever ngrok restarts.

## Running tests

```
pytest
```

Covers the Gemini scorer (valid response, invalid/malformed response, and rate-limit retry-then-fallback) and the HubSpot webhook v3 signature check (valid, forged, tampered body, expired timestamp).

## Screenshots

See [`docs/screenshots/`](docs/screenshots/).

## Known limitations

- Gemini's free-tier key is capped at a small number of `generate_content` requests per day (we hit this limit while testing); scoring many contacts in a short window can exhaust it, after which every contact falls back to a safe `Cold` result rather than crashing. A paid Gemini key removes this limit.
- Salesforce's OAuth token response doesn't include an expiry, so the app doesn't proactively check token age; it refreshes reactively only after an API call returns 401.
- The Salesforce polling fallback and the HubSpot "skip if already scored" logic both key off whether `ai_score` is empty, not a creation timestamp - clearing a contact's score manually will cause it to be re-scored on the next pass.
- ngrok's free tier issues a new URL on every restart, which has to be re-applied to the HubSpot webhook config and the Salesforce Apex class/Remote Site Setting by hand each time.
- This was built and tested against developer/sandbox test accounts with a small number of fake contacts; it hasn't been tested with large contact volumes or under production load.
