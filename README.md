# CredoLens

CredoLens is an evidence-led credibility checker for news, articles, and research papers. This repository is being built in gated phases; the current implementation covers the Flask foundation, SQLAlchemy models, authentication, and Brevo transactional email delivery.

## Requirements

- Python 3.11 or newer
- MySQL 8 for production (SQLite is supported for local smoke tests)
- A Brevo account and a verified sender address to send real email

## Local setup

### 1. Create and activate a virtual environment

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install packages and configure environment

```bash
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS/Linux, use `cp .env.example .env`.

Edit `.env` and set a long random `SECRET_KEY`. For a quick local run, the default SQLite database works. For MySQL, create a database and user, then set `DATABASE_URL` to:

```text
mysql+pymysql://USERNAME:PASSWORD@HOST:3306/credo_lens?charset=utf8mb4
```

Do not commit `.env`.

### 3. Set up Brevo email

1. Sign in at https://app.brevo.com/.
2. Open Settings → SMTP & API → API Keys (the API key is used only as an HTTPS API credential).
3. Create an API key and place it in `BREVO_API_KEY`.
4. Verify a sender email address in Brevo and set `BREVO_SENDER_EMAIL`.
5. Set `APP_BASE_URL` to the address where the Flask app is running.

CredoLens sends messages through Brevo's HTTPS transactional email endpoint. It does not use SMTP. If Brevo is not configured, registration still creates the account but no verification email is sent; configure Brevo before expecting email verification to work.

### 4. Create the database tables

The initial Alembic migration is already included. After configuring `DATABASE_URL`, apply it:

```bash
flask --app wsgi:app db upgrade
```

For later model changes, generate and apply a new revision:

```bash
flask --app wsgi:app db migrate -m "describe the schema change"
flask --app wsgi:app db upgrade
```

### 5. Start the server

```bash
flask --app wsgi:app run --debug
```

Open http://127.0.0.1:5000/health. It should return a healthy status after the database is available.

## Authentication API

First obtain a CSRF token:

```bash
curl -c cookies.txt http://127.0.0.1:5000/api/v1/csrf
```

Send the returned `csrf_token` as `X-CSRFToken` and preserve the session cookie for state-changing requests.

- `POST /api/v1/auth/register` — JSON: `{"email":"you@example.com","password":"at-least-12-characters"}`
- `POST /api/v1/auth/login` — JSON: `{"email":"you@example.com","password":"..."}`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/verify-email` — JSON: `{"token":"token-from-email-link"}`
- `POST /api/v1/auth/resend-verification` — JSON: `{"email":"you@example.com"}`
- `POST /api/v1/auth/forgot-password` — JSON: `{"email":"you@example.com"}`
- `POST /api/v1/auth/reset-password` — JSON: `{"token":"...","password":"new-at-least-12-character-password"}`

Auth tokens are cryptographically random, single-use, time-limited, and stored only as SHA-256 hashes. Passwords are stored using Werkzeug's scrypt password hashing. Login is blocked until email verification succeeds. Password reset responses do not disclose whether an account exists.

## Notes

- Set `SESSION_COOKIE_SECURE=true` behind HTTPS in production.
- Configure exact trusted origins in `ALLOWED_ORIGINS`; do not use wildcard origins with credentials.
- The default rate limiter uses in-memory storage for development. Use Redis-backed storage before running multiple production instances.
- The responsive website UI is served from `templates/index.html`, `static/css/style.css`, and `static/js/app.js`. The current interface includes account access and recovery, text/URL/PDF input, evidence-review results, and a print-to-PDF report action. Browser extension work and production deployment remain separate future tasks.


## Admin account and login activity

To enable the private admin dashboard, add the email address of the account that should be an administrator to your local or deployment environment variables:

```env
ADMIN_EMAILS=your-admin-email@example.com
```

Use comma-separated addresses if more than one administrator is required. The matching account is granted admin access after its next successful password, email OTP, or Google sign-in. Sign out and sign in again if the account was already logged in when the setting was added.

The admin dashboard displays registered account email, verification/active status, account creation time, last successful login, and recent sign-in method/time. Its API is protected by a server-side admin check. Passwords, password hashes, OTPs, and authentication tokens are never returned by the dashboard.

Apply the database migration after pulling the changes:

```powershell
flask --app wsgi:app db upgrade
```
