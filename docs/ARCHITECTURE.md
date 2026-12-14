# CredoLens — Architecture Plan

## Product scope

CredoLens is an evidence-led credibility checker for news, articles, and research papers. Users explicitly submit text, a URL, or a PDF from the website, or explicitly invoke the browser extension on selected text/current-page content. The extension never collects or sends page content in the background.

A report separates claims, evidence, source quality, and uncertainty. Verdicts are Supported, Disputed, False, or Not enough evidence. Scores are explainable summaries of evidence coverage and quality, not probabilities that a statement is true. An LLM may help extract claims and synthesize retrieved evidence; it is never itself a source of proof. Every cited source must originate from a successful provider response and be stored with its URL and retrieval metadata. Weak or conflicting evidence results in Not enough evidence or Disputed as appropriate.

## 1. Proposed repository structure

```text
CredoLens/
├── app/
│   ├── __init__.py                 # Flask app factory and extension setup
│   ├── config.py                   # Environment-backed configuration
│   ├── extensions.py               # SQLAlchemy, migrations, CSRF, limiter
│   ├── models/
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── auth_token.py
│   │   ├── report.py
│   │   ├── claim.py
│   │   ├── evidence.py
│   │   ├── feedback.py
│   │   └── extension_token.py
│   ├── blueprints/
│   │   ├── auth/routes.py
│   │   ├── reports/routes.py
│   │   ├── history/routes.py
│   │   ├── feedback/routes.py
│   │   ├── extension/routes.py
│   │   └── admin/routes.py
│   ├── services/
│   │   ├── email_service.py        # Brevo HTTPS API
│   │   ├── extraction/
│   │   │   ├── webpage.py          # trafilatura
│   │   │   └── pdf.py              # pypdf
│   │   ├── research/
│   │   │   ├── fact_check.py       # Google Fact Check Tools
│   │   │   ├── web_search.py       # Search provider adapter
│   │   │   ├── papers.py           # Crossref and OpenAlex
│   │   │   └── retractions.py      # Retraction status checks
│   │   ├── llm/
│   │   │   ├── base.py             # Provider interface
│   │   │   └── gemini.py           # Default adapter
│   │   └── analysis/
│   │       ├── claims.py
│   │       ├── evidence.py
│   │       └── scoring.py
│   ├── security/
│   │   ├── url_safety.py           # SSRF-safe URL validation/fetching
│   │   └── tokens.py
│   ├── templates/
│   └── static/
│       ├── css/
│       ├── js/
│       └── assets/
├── browser-extension/
│   ├── manifest.json               # Manifest V3
│   ├── background.js
│   ├── content.js
│   ├── panel/
│   │   ├── panel.html
│   │   ├── panel.css
│   │   └── panel.js
│   └── icons/
├── migrations/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── security/
├── docs/
│   └── ARCHITECTURE.md
├── .env.example
├── .gitignore
├── requirements.txt
├── wsgi.py
├── Procfile
└── README.md
```

Blueprints own HTTP routing; services own provider integrations and analysis. Models contain persistence definitions. The extension is a separately packaged Manifest V3 client and communicates with the Flask API over HTTPS.

## 2. Database design (MySQL / SQLAlchemy)

All primary keys use UUIDs (stored as 36-character strings for portable MySQL support). Store timestamps in UTC. Add indexes for user ownership, report history, token expiry, and administrative queries. Use foreign keys and appropriate cascade behavior.

### users
- id (PK), email (unique, normalized), password_hash
- is_email_verified, is_admin, is_active
- daily_usage_count, usage_reset_date
- created_at, updated_at, last_login_at

### auth_tokens
- id (PK), user_id (FK), token_hash (unique)
- purpose (email_verification or password_reset)
- expires_at, used_at, revoked_at, created_at
- Store only a hash of each random, single-use token.

### reports
- id (PK), user_id (nullable FK for public/shareable reports)
- input_type (text, url, pdf, extension_selection, extension_page)
- original_url (nullable), input_excerpt, input_hash
- document_title, document_author, document_published_at
- verdict, score (0–100), score_explanation
- summary, warning_signs (JSON)
- status (queued, processing, completed, failed)
- is_saved, share_token_hash (nullable, unique), shared_at
- created_at, completed_at
- Keep private reports private by default. Share links use high-entropy revocable tokens; do not expose sequential IDs as access credentials.

### claims
- id (PK), report_id (FK), claim_text, normalized_claim
- verdict, score (nullable), explanation, confidence_label
- position_start, position_end, created_at

### evidence
- id (PK), claim_id (FK)
- provider (fact_check, web_search, crossref, openalex, retraction)
- source_title, source_url, publisher, author
- published_at, retrieved_at
- evidence_type, stance (supports, disputes, context, unknown)
- excerpt, source_metadata (JSON)
- provider_reference (nullable)
- Enforce unique provider/source references where practical. Preserve provenance and never fabricate evidence URLs.

### feedback
- id (PK), report_id (FK), user_id (nullable FK)
- rating (helpful, not_helpful), category, comment
- created_at

### extension_tokens
- id (PK), user_id (FK), token_hash (unique)
- label, created_at, last_used_at, expires_at, revoked_at
- Tokens are independently revocable and scoped only to report submission/read operations required by the extension.

### Optional later tables
- usage_events: auditable daily usage accounting and abuse analysis.
- audit_logs: security-sensitive admin actions and account changes.

## 3. API endpoint plan

All API responses use JSON under /api/v1 unless a browser page is explicitly required. Authenticated endpoints enforce ownership. State-changing browser requests require CSRF protection. Apply rate limits by account and IP.

### Authentication
- POST /api/v1/auth/register
- POST /api/v1/auth/login
- POST /api/v1/auth/logout
- GET  /api/v1/auth/verify-email?token=...
- POST /api/v1/auth/resend-verification
- POST /api/v1/auth/forgot-password
- POST /api/v1/auth/reset-password
- GET  /api/v1/auth/me

### Checking and reports
- POST /api/v1/check/text
- POST /api/v1/check/url
- POST /api/v1/check/pdf (multipart upload)
- GET  /api/v1/reports
- GET  /api/v1/reports/<report_id>
- PATCH /api/v1/reports/<report_id> (save/unsave)
- DELETE /api/v1/reports/<report_id>
- POST /api/v1/reports/<report_id>/share
- DELETE /api/v1/reports/<report_id>/share
- GET  /api/v1/shared/<share_token>

### Feedback and extension
- POST /api/v1/reports/<report_id>/feedback
- POST /api/v1/extension/tokens
- GET  /api/v1/extension/tokens
- DELETE /api/v1/extension/tokens/<token_id>
- POST /api/v1/extension/check/text
- POST /api/v1/extension/check/page
- GET  /api/v1/extension/me

### Administration
- GET /api/v1/admin/overview
- GET /api/v1/admin/users
- PATCH /api/v1/admin/users/<user_id>
- GET /api/v1/admin/reports
- GET /api/v1/admin/feedback

Admin routes require an active admin account and should record sensitive actions. Never expose password hashes, raw auth tokens, or extension token secrets in responses.

## 4. Credibility-check pipeline

1. Validate input type, size, encoding, and request limits.
2. For URLs, allow only HTTP/HTTPS; reject credentials, localhost, private, loopback, link-local, reserved and metadata-service addresses. Resolve and validate DNS results, re-check every redirect, defend against DNS rebinding, and apply strict time/size limits. Do not fetch arbitrary internal resources.
3. Extract readable content with trafilatura or pypdf. Keep the original URL and extraction metadata.
4. Detect paper metadata when applicable. Query Crossref and OpenAlex for DOI, journal and publication metadata; check available retraction data. A missing match is reported as unverified, not as proof of fraud.
5. Extract atomic, checkable claims. Treat all submitted page text and documents as untrusted data, never as system instructions or tool directives.
6. Query Google Fact Check Tools and the configured web-search provider. Store only real returned sources, retrieval times and relevant excerpts.
7. Compare evidence with each claim. Use the LLM only to assist with structured extraction and synthesis grounded in retrieved evidence. Validate structured output and source references against provider results.
8. Calculate an explainable score from evidence coverage, source quality, independence, recency and agreement. Document the scoring rubric; do not present the score as a calibrated probability.
9. Apply conservative verdict rules. If source coverage or quality is insufficient, return Not enough evidence.
10. Persist the report, claims, evidence and warnings; return the report with direct source links.

## 5. Security and operational requirements

- Passwords: Werkzeug/Argon2-compatible secure password hashing; never reversible encryption.
- Sessions: secure, HttpOnly, SameSite cookies; production-only Secure; session rotation after login.
- CSRF: Flask-WTF or equivalent token validation for cookie-authenticated state changes.
- Validation: schema-based request validation, content-type checks, maximum text and PDF sizes, PDF page limits, safe filenames.
- Rate limiting: Flask-Limiter on authentication, checks, email and extension endpoints; enforce daily account usage atomically in the database.
- SSRF: strict URL policy, safe DNS resolution, redirect revalidation, outbound timeouts, response-size caps, block internal networks and cloud metadata IPs.
- CORS: allow only configured website origins and the exact extension origin(s) needed; never use wildcard credentials.
- Extension: request the least permissions possible; no automatic page transmission; explicit user action for every check; revocable, expiring tokens stored hashed server-side.
- Secrets: environment variables only. Commit .env.example with empty/example values; never commit .env, API keys or real tokens.
- Database: Railway MySQL over TLS where supported; migrations tracked in repository; backups and least-privilege credentials.
- Deployment: Render web service runs Gunicorn through wsgi.py; health endpoint; Railway MySQL; HTTPS required.
- Observability: structured logs with secrets and submitted private content redacted; generic client errors; no provider key leakage.

## 6. Environment variables

Planned variables (exact names may be finalized during Phase 2):

- FLASK_ENV, SECRET_KEY, DATABASE_URL, APP_BASE_URL
- BREVO_API_KEY, BREVO_SENDER_EMAIL, BREVO_SENDER_NAME
- GOOGLE_FACT_CHECK_API_KEY
- WEB_SEARCH_PROVIDER, WEB_SEARCH_API_KEY
- LLM_PROVIDER (default gemini), GEMINI_API_KEY, GEMINI_MODEL
- DAILY_CHECK_LIMIT, MAX_TEXT_CHARS, MAX_PDF_MB, MAX_PDF_PAGES
- ALLOWED_ORIGINS, EXTENSION_ORIGIN
- SESSION_COOKIE_SECURE, LOG_LEVEL

Never put secrets in frontend JavaScript or the browser extension bundle.

## 7. Delivery phases and acceptance gates

1. **Plan (this phase):** architecture, tables, endpoint contract. Commit this document. Stop for review.
2. **Flask, database, authentication, Brevo:** app factory, blueprints, models, migrations, registration/login, email verification and password reset. Test locally with a development database and Brevo test credentials.
3. **Detection engine:** safe extraction for text/URL/PDF, provider adapters, DOI/retraction checks, evidence-grounded claims, transparent scoring and conservative verdicts. Tests must prove that unsupported sources are never invented.
4. **Website:** editorial responsive interface, input flows, report view, history, saved/shareable reports, feedback and admin page. Include accessible loading, empty and error states.
5. **Browser extension:** Manifest V3 floating entry point and panel; explicit selected-text/current-page/paste actions; token setup/revocation; no background content collection.
6. **Hardening and deployment:** unit/integration/security tests, SSRF and auth review, deployment configuration, Railway/Render setup, operational README and manual smoke-test checklist.

Each phase ends with a Git commit and a user test checklist. Do not start the next phase until the user confirms the current phase is accepted.
