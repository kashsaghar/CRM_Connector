# Architecture

## Flow

```mermaid
flowchart TD
    subgraph browser["Your browser"]
        UI[Index page: connect links, contact table, Score All button]
    end

    subgraph app["crm-ai-connector (FastAPI)"]
        AUTH["/connect/{crm}, /callback/{crm}\n(OAuth + PKCE for Salesforce)"]
        DB[(SQLite\ntokens + oauth_state)]
        CONTACTS["/contacts, /score"]
        SCORER[ai/scorer.py\nGemini structured output\nretry + backoff + fallback]
        SERVICE[services/scoring_service.py\nfetch -> score -> write back]
        WEBHOOKS["/webhooks/hubspot\n/webhooks/salesforce"]
        POLL[services/polling_service.py\n60s fallback, Salesforce only]
    end

    subgraph hubspot["HubSpot"]
        HS_OAUTH[OAuth authorize/token]
        HS_API[Contacts API\nai_score / ai_summary properties]
        HS_HOOK[contact.creation webhook\nv3 signature]
    end

    subgraph salesforce["Salesforce"]
        SF_OAUTH[OAuth authorize/token\nPKCE + client secret]
        SF_API[Contact SOQL/REST\nAI_Score__c / AI_Summary__c]
        SF_TRIGGER[Apex trigger\nafter insert -> future callout]
    end

    subgraph gemini["Gemini API"]
        GEMINI_MODEL[generate_content\nJSON schema: Hot/Warm/Cold + summary]
    end

    UI -->|click Connect| AUTH
    AUTH <--> HS_OAUTH
    AUTH <--> SF_OAUTH
    AUTH --> DB

    UI -->|GET /contacts, POST /score| CONTACTS
    CONTACTS --> SERVICE
    SERVICE <--> HS_API
    SERVICE <--> SF_API
    SERVICE --> SCORER
    SCORER <--> GEMINI_MODEL

    HS_HOOK -->|POST, signed| WEBHOOKS
    SF_TRIGGER -->|POST, shared secret| WEBHOOKS
    WEBHOOKS --> SERVICE

    POLL --> SERVICE
```

## Notes on the flow

- **OAuth**: `/connect/{crm}` generates a random `state` (and, for Salesforce, a PKCE `code_verifier`/`code_challenge` pair), stores it in SQLite, and redirects to the provider. `/callback/{crm}` validates `state` against that stored row (single-use - deleted on read) before exchanging the authorization `code` for tokens. Tokens (and Salesforce's `instance_url`) are stored in the same SQLite file; a refresh that doesn't return a new `refresh_token` keeps the existing one instead of overwriting it with null.
- **CRMClient interface**: `HubSpotClient` and `SalesforceClient` both implement `get_contacts()`, `update_score()`, and `refresh_token()`. `scoring_service.py` only calls this interface, so it never branches on which CRM it's talking to.
- **Scoring**: Gemini is called with a JSON response schema that restricts `score` to `Hot`/`Warm`/`Cold`, validated again with pydantic on the way back. Failures (including rate limits) retry with exponential backoff; if every attempt fails, a safe `Cold` / "needs manual review" result is returned instead of raising.
- **Write-back**: HubSpot gets `ai_score` (enumeration) and `ai_summary` (string) contact properties via `PATCH`. Salesforce gets `AI_Score__c` (plain text) and `AI_Summary__c` (long text area, summary truncated to fit) via `PATCH` to the sobject REST endpoint.
- **Webhooks**: HubSpot is subscribed to `object.creation` on contacts only (not property changes - subscribing to changes too would create a write-back loop, since scoring itself changes properties). Every inbound HubSpot request is verified against its v3 HMAC signature and a 5-minute replay window before being processed. Salesforce has no native outbound webhook for new records, so an Apex trigger (`after insert`) enqueues an async `@future(callout=true)` method that POSTs to `/webhooks/salesforce` with a shared-secret header.
- **Polling fallback (Salesforce only)**: when `SALESFORCE_POLLING_ENABLED=true`, a background task re-runs the normal "score anything without an `ai_score`" pass every 60 seconds, as a safety net for any Apex callout that didn't fire or failed.
