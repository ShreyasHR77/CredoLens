import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, current_app, jsonify, render_template_string, request, session
from sqlalchemy import select

from app.extensions import db, limiter
from app.models import AuthToken, LoginEvent, User
from app.services.email_service import EmailDeliveryError, send_transactional_email

auth_bp = Blueprint("auth", __name__)


def _now():
    return datetime.now(timezone.utc)


def _hash_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _hash_otp(code):
    secret = current_app.config["SECRET_KEY"]
    if isinstance(secret, str):
        secret = secret.encode("utf-8")
    return hmac.new(secret, code.encode("utf-8"), hashlib.sha256).hexdigest()


def _new_token(user, purpose, lifetime):
    raw = secrets.token_urlsafe(32)
    record = AuthToken(
        user=user,
        token_hash=_hash_token(raw),
        purpose=purpose,
        expires_at=_now() + lifetime,
    )
    db.session.add(record)
    return raw


def _send_action_email(user, raw_token, purpose):
    if purpose == "email_verification":
        path = "verify-email"
        subject = "Verify your CredoLens email"
        lifetime_text = "24 hours"
        action = "Verify email address"
    else:
        path = "reset-password"
        subject = "Reset your CredoLens password"
        lifetime_text = f"{current_app.config['PASSWORD_RESET_MINUTES']} minutes"
        action = "Reset password"

    link = f"{current_app.config['APP_BASE_URL']}/api/v1/auth/{path}?token={raw_token}"
    safe_link = link.replace("&", "&amp;").replace('"', "&quot;")
    html = (
        f"<p>{action} for your CredoLens account:</p>"
        f'<p><a href="{safe_link}">{action}</a></p>'
        f"<p>This link expires in {lifetime_text}. If you did not request this, "
        "you can ignore this message.</p>"
    )
    text = (
        f"{action}: {link}\nThis link expires in {lifetime_text}. "
        "If you did not request this, ignore this message."
    )
    return send_transactional_email(user.email, subject, html, text)


def _consume_token(raw, purpose):
    if not isinstance(raw, str) or not raw or len(raw) > 200:
        return None
    token = db.session.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == _hash_token(raw),
            AuthToken.purpose == purpose,
        )
    )
    if token is None or not token.is_valid():
        return None
    return token


def _json_body():
    return request.get_json(silent=True) or {}


def _issue_email_otp(user, purpose):
    latest = db.session.scalar(
        select(AuthToken).where(
            AuthToken.user_id == user.id, AuthToken.purpose == purpose
        ).order_by(AuthToken.created_at.desc())
    )
    if latest is not None:
        created = latest.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        elapsed = (_now() - created).total_seconds()
        if elapsed < current_app.config["EMAIL_OTP_RESEND_SECONDS"]:
            wait = max(1, int(current_app.config["EMAIL_OTP_RESEND_SECONDS"] - elapsed))
            return False, wait

    for old in user.auth_tokens:
        if old.purpose == purpose and old.used_at is None and old.revoked_at is None:
            old.revoked_at = _now()

    code = f"{secrets.randbelow(1_000_000):06d}"
    record = AuthToken(
        user=user,
        token_hash=_hash_otp(code),
        purpose=purpose,
        expires_at=_now() + timedelta(minutes=current_app.config["EMAIL_OTP_MINUTES"]),
    )
    db.session.add(record)
    db.session.commit()

    minutes = current_app.config["EMAIL_OTP_MINUTES"]
    action = "email verification" if purpose == "registration_otp" else "sign-in"
    html = (
        f"<p>Your CredoLens {action} code is:</p>"
        f'<p style="font-size:28px;font-weight:700;letter-spacing:6px">{code}</p>'
        f"<p>This code expires in {minutes} minutes. Do not share it with anyone.</p>"
    )
    text = f"Your CredoLens {action} code is {code}. It expires in {minutes} minutes. Do not share it."
    try:
        sent = send_transactional_email(
            user.email, f"Your CredoLens {action} code", html, text
        )
    except EmailDeliveryError:
        record.revoked_at = _now()
        db.session.commit()
        current_app.logger.warning("OTP email delivery failed for user %s", user.id)
        return False, 0
    if not sent:
        record.revoked_at = _now()
        db.session.commit()
        current_app.logger.warning("OTP email delivery is not configured for user %s", user.id)
        return False, 0
    return True, 0

@auth_bp.post("/register")
@limiter.limit(lambda: current_app.config["AUTH_RATE_LIMIT"])
def register():
    data = _json_body()
    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Email and password are required."}), 400
    try:
        normalized_email = validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return jsonify({"error": "Enter a valid email address."}), 400
    if len(password) < 12 or len(password) > 128:
        return jsonify({"error": "Password must be 12 to 128 characters long."}), 400

    user = db.session.scalar(select(User).where(User.email == normalized_email))
    is_new_user = user is None
    if user is not None and (user.is_email_verified or not user.is_active):
        return jsonify({"error": "An account with this email already exists. Please sign in instead."}), 409

    if is_new_user:
        user = User(email=normalized_email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
    else:
        # An earlier attempt may have created an unverified pending account.
        # Allow the owner to retry registration and receive a fresh code.
        user.set_password(password)
        db.session.commit()

    try:
        sent, wait = _issue_email_otp(user, "registration_otp")
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Registration OTP flow failed")
        sent, wait = False, 0

    if not sent:
        if wait:
            return jsonify({
                "error": f"Please wait {wait} seconds before requesting another verification code."
            }), 429
        # Never leave an unusable account behind when delivery fails.
        db.session.delete(user)
        db.session.commit()
        return jsonify({
            "error": "We could not send the verification code, so no account was created. Please try again shortly."
        }), 503

    _sync_user_workbook_safely()
    return jsonify({
        "message": "Verification code sent. Enter the six-digit code from your email to activate your account.",
        "email_sent": True,
        "otp_required": True,
    }), 201

@auth_bp.post("/login")
@limiter.limit(lambda: current_app.config["AUTH_RATE_LIMIT"])
def login():
    data = _json_body()
    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Email and password are required."}), 400
    user = db.session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_active or not user.check_password(password):
        return jsonify({"error": "Invalid email or password."}), 401
    if not user.is_email_verified:
        return jsonify({"error": "Verify your email before signing in."}), 403

    session.clear()
    session["user_id"] = user.id
    session.permanent = True
    _record_login(user, "password")
    db.session.commit()
    _sync_user_workbook_safely()
    return jsonify({"user": user.to_dict()}), 200


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"message": "Signed out."}), 200


@auth_bp.get("/me")
def me():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"user": None}), 200
    user = db.session.get(User, user_id)
    if user is None or not user.is_active:
        session.clear()
        return jsonify({"user": None}), 200
    return jsonify({"user": user.to_dict()}), 200


@auth_bp.get("/verify-email")
def verify_email_page():
    raw_token = request.args.get("token", "")
    if not raw_token or len(raw_token) > 200:
        return "Verification link is missing or invalid.", 400
    return render_template_string(
        """<!doctype html><html lang="en"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Verify email — CredoLens</title>
        <body style="font:16px system-ui;max-width:560px;margin:12vh auto;padding:24px;color:#191919">
        <h1>Verify your email</h1><p>Confirm this address to activate your CredoLens account.</p>
        <button id="verify" type="button">Verify email address</button><p id="status" role="status"></p>
        <script>
        const token = {{ token|tojson }};
        document.getElementById("verify").addEventListener("click", async () => {
          const status = document.getElementById("status");
          status.textContent = "Verifying…";
          try {
            const csrfResponse = await fetch("/api/v1/csrf", {credentials:"same-origin"});
            const csrfData = await csrfResponse.json();
            const response = await fetch("/api/v1/auth/verify-email", {
              method:"POST", credentials:"same-origin",
              headers:{"Content-Type":"application/json","X-CSRFToken":csrfData.csrf_token},
              body:JSON.stringify({token})
            });
            const result = await response.json();
            status.textContent = result.message || result.error || "Unable to verify email.";
          } catch (_) { status.textContent = "Network error. Please try again."; }
        });
        </script></body></html>""",
        token=raw_token,
    )


@auth_bp.get("/reset-password")
def reset_password_page():
    raw_token = request.args.get("token", "")
    if not raw_token or len(raw_token) > 200:
        return "Password reset link is missing or invalid.", 400
    return render_template_string(
        """<!doctype html><html lang="en"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Reset password — CredoLens</title>
        <body style="font:16px system-ui;max-width:560px;margin:12vh auto;padding:24px;color:#191919">
        <h1>Choose a new password</h1><p>Use at least 12 characters.</p>
        <form id="reset-form"><label for="password">New password</label>
        <input id="password" type="password" minlength="12" maxlength="128" required autocomplete="new-password">
        <button type="submit">Update password</button></form><p id="status" role="status"></p>
        <script>
        const token = {{ token|tojson }};
        document.getElementById("reset-form").addEventListener("submit", async (event) => {
          event.preventDefault();
          const status = document.getElementById("status");
          status.textContent = "Updating password…";
          try {
            const csrfResponse = await fetch("/api/v1/csrf", {credentials:"same-origin"});
            const csrfData = await csrfResponse.json();
            const response = await fetch("/api/v1/auth/reset-password", {
              method:"POST", credentials:"same-origin",
              headers:{"Content-Type":"application/json","X-CSRFToken":csrfData.csrf_token},
              body:JSON.stringify({token,password:document.getElementById("password").value})
            });
            const result = await response.json();
            status.textContent = result.message || result.error || "Unable to reset password.";
          } catch (_) { status.textContent = "Network error. Please try again."; }
        });
        </script></body></html>""",
        token=raw_token,
    )


@auth_bp.post("/verify-email")
@limiter.limit("10 per hour")
def verify_email():
    token = _consume_token(_json_body().get("token"), "email_verification")
    if token is None:
        return jsonify({"error": "This verification link is invalid or expired."}), 400
    token.used_at = _now()
    token.user.is_email_verified = True
    for old in token.user.auth_tokens:
        if old.purpose == "email_verification" and old.id != token.id:
            old.revoked_at = _now()
    db.session.commit()
    return jsonify({"message": "Email verified. You can now sign in."}), 200


@auth_bp.post("/resend-verification")
@limiter.limit("3 per hour")
def resend_verification():
    email = _json_body().get("email")
    if not isinstance(email, str):
        return jsonify({"message": "If the account needs verification, an email will be sent."}), 200
    user = db.session.scalar(select(User).where(User.email == email.strip().lower()))
    if user and not user.is_email_verified and user.is_active:
        raw = _new_token(
            user, "email_verification",
            timedelta(hours=current_app.config["EMAIL_VERIFICATION_HOURS"]),
        )
        db.session.commit()
        try:
            _send_action_email(user, raw, "email_verification")
        except EmailDeliveryError:
            current_app.logger.warning("Verification resend failed for user %s", user.id)
    return jsonify({"message": "If the account needs verification, an email will be sent."}), 200


@auth_bp.post("/forgot-password")
@limiter.limit("3 per hour")
def forgot_password():
    email = _json_body().get("email")
    if isinstance(email, str):
        user = db.session.scalar(select(User).where(User.email == email.strip().lower()))
        if user and user.is_active:
            raw = _new_token(
                user, "password_reset",
                timedelta(minutes=current_app.config["PASSWORD_RESET_MINUTES"]),
            )
            db.session.commit()
            try:
                _send_action_email(user, raw, "password_reset")
            except EmailDeliveryError:
                current_app.logger.warning("Password reset email failed for user %s", user.id)
    return jsonify({
        "message": "If an active account matches that address, password reset instructions will be sent."
    }), 200


@auth_bp.post("/reset-password")
@limiter.limit("5 per hour")
def reset_password():
    data = _json_body()
    password = data.get("password")
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        return jsonify({"error": "Password must be 12 to 128 characters long."}), 400
    token = _consume_token(data.get("token"), "password_reset")
    if token is None:
        return jsonify({"error": "This reset link is invalid or expired."}), 400

    token.used_at = _now()
    token.user.set_password(password)
    token.user.auth_tokens  # load related tokens before revocation
    for old in token.user.auth_tokens:
        if old.purpose == "password_reset" and old.id != token.id:
            old.revoked_at = _now()
    db.session.commit()
    return jsonify({"message": "Password updated. You can sign in now."}), 200


@auth_bp.post("/otp/request")
@limiter.limit("3 per minute")
def request_email_otp():
    data = _json_body()
    email = data.get("email")
    if not isinstance(email, str):
        return jsonify({"message": "If an eligible account exists, a code will be sent."}), 200
    try:
        normalized = validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return jsonify({"message": "If an eligible account exists, a code will be sent."}), 200

    user = db.session.scalar(select(User).where(User.email == normalized))
    if user is None or not user.is_active:
        return jsonify({"message": "If an eligible account exists, a code will be sent."}), 200

    purpose = "email_otp" if user.is_email_verified else "registration_otp"
    sent, wait = _issue_email_otp(user, purpose)
    if wait:
        return jsonify({"error": f"Please wait {wait} seconds before requesting another code."}), 429
    return jsonify({
        "message": "If an eligible account exists, a code will be sent.",
        "email_sent": sent,
    }), 200


@auth_bp.post("/otp/verify")
@limiter.limit("10 per minute")
def verify_email_otp():
    data = _json_body()
    email = data.get("email")
    code = data.get("code")
    if not isinstance(email, str) or not isinstance(code, str) or not code.isdigit() or len(code) != 6:
        return jsonify({"error": "Enter the six-digit code sent to your email."}), 400
    try:
        normalized = validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return jsonify({"error": "The code is invalid or expired."}), 400

    user = db.session.scalar(select(User).where(User.email == normalized))
    if user is None or not user.is_active:
        return jsonify({"error": "The code is invalid or expired."}), 400
    purpose = "email_otp" if user.is_email_verified else "registration_otp"
    token = db.session.scalar(
        select(AuthToken).where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
            AuthToken.revoked_at.is_(None),
        ).order_by(AuthToken.created_at.desc())
    )
    if token is None or not token.is_valid() or token.attempts >= current_app.config["EMAIL_OTP_MAX_ATTEMPTS"]:
        return jsonify({"error": "The code is invalid or expired. Request a new one."}), 400

    token.attempts += 1
    if not hmac.compare_digest(token.token_hash, _hash_otp(code)):
        if token.attempts >= current_app.config["EMAIL_OTP_MAX_ATTEMPTS"]:
            token.revoked_at = _now()
        db.session.commit()
        return jsonify({"error": "The code is invalid or expired."}), 400

    token.used_at = _now()
    if purpose == "registration_otp":
        user.is_email_verified = True
    for old in user.auth_tokens:
        if old.purpose == purpose and old.id != token.id and old.used_at is None:
            old.revoked_at = _now()
    session.clear()
    session["user_id"] = user.id
    session.permanent = True
    _record_login(user, "email_otp")
    db.session.commit()
    _sync_user_workbook_safely()
    return jsonify({"user": user.to_dict(), "message": "Email verified. You are signed in."}), 200




@auth_bp.get("/google-client-config")
def google_client_config():
    return jsonify({"client_id": current_app.config.get("GOOGLE_CLIENT_ID", "")}), 200

@auth_bp.post("/google")
@limiter.limit("10 per minute")
def google_login():
    credential = _json_body().get("credential")
    client_id = current_app.config.get("GOOGLE_CLIENT_ID", "")
    if not client_id:
        return jsonify({"error": "Google Sign-In is not configured yet."}), 503
    if not isinstance(credential, str) or len(credential) > 10000:
        return jsonify({"error": "Google sign-in could not be verified."}), 400
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token
        claims = id_token.verify_oauth2_token(
            credential, google_requests.Request(), audience=client_id
        )
    except Exception:
        return jsonify({"error": "Google sign-in could not be verified. Please try again."}), 401

    email = claims.get("email", "")
    google_sub = claims.get("sub", "")
    if claims.get("email_verified") is not True or not email or not google_sub:
        return jsonify({"error": "Google must confirm your email address before sign-in."}), 401
    try:
        normalized = validate_email(email, check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return jsonify({"error": "Google sign-in returned an invalid email address."}), 400

    user = db.session.scalar(select(User).where(User.google_sub == google_sub))
    if user is None:
        user = db.session.scalar(select(User).where(User.email == normalized))
        if user is not None and not user.is_email_verified:
            return jsonify({"error": "Verify this email using the original sign-in method before linking Google."}), 403
        if user is None:
            user = User(
                email=normalized,
                google_sub=google_sub,
                is_email_verified=True,
                is_active=True,
            )
            user.set_password(secrets.token_urlsafe(48))
            db.session.add(user)
            db.session.flush()
        elif user.google_sub not in (None, google_sub):
            return jsonify({"error": "This account is linked to a different Google identity."}), 409
        else:
            user.google_sub = google_sub
    if not user.is_active:
        return jsonify({"error": "This account is not active."}), 403

    session.clear()
    session["user_id"] = user.id
    session.permanent = True
    _record_login(user, "google")
    db.session.commit()
    _sync_user_workbook_safely()
    return jsonify({"user": user.to_dict()}), 200


def _sync_user_workbook_safely():
    try:
        from app.services.user_excel_sync import sync_registered_users_to_excel
        sync_registered_users_to_excel()
    except Exception:
        current_app.logger.exception("Could not update the local registered-users workbook")


def _record_login(user, method):
    allowed_admins = current_app.config.get("ADMIN_EMAILS", set())
    if user.email.lower() in allowed_admins:
        user.is_admin = True
    user.last_login_at = _now()
    db.session.add(LoginEvent(user_id=user.id, method=method, occurred_at=_now()))


@auth_bp.get("/admin/login-activity")
def admin_login_activity():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Authentication required."}), 401
    current_user = db.session.get(User, user_id)
    if current_user is None or not current_user.is_active or not current_user.is_admin:
        return jsonify({"error": "Administrator access required."}), 403

    users = db.session.scalars(select(User).order_by(User.created_at.desc()).limit(500)).all()
    events = db.session.scalars(
        select(LoginEvent).order_by(LoginEvent.occurred_at.desc()).limit(500)
    ).all()
    return jsonify({
        "users": [{
            "id": user.id,
            "email": user.email,
            "verified": user.is_email_verified,
            "active": user.is_active,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "is_admin": user.is_admin,
        } for user in users],
        "login_activity": [{
            "email": event.user.email if event.user else "Deleted account",
            "method": event.method,
            "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
        } for event in events],
    }), 200
