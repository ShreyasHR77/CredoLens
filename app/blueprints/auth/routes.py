import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, current_app, jsonify, render_template_string, request, session
from sqlalchemy import select

from app.extensions import db, limiter
from app.models import AuthToken, User
from app.services.email_service import EmailDeliveryError, send_transactional_email

auth_bp = Blueprint("auth", __name__)


def _now():
    return datetime.now(timezone.utc)


def _hash_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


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
    if db.session.scalar(select(User.id).where(User.email == normalized_email)):
        return jsonify({"error": "An account with this email already exists."}), 409

    user = User(email=normalized_email)
    user.set_password(password)
    raw_token = _new_token(
        user, "email_verification",
        timedelta(hours=current_app.config["EMAIL_VERIFICATION_HOURS"]),
    )
    db.session.add(user)
    db.session.commit()

    try:
        sent = _send_action_email(user, raw_token, "email_verification")
    except EmailDeliveryError:
        current_app.logger.warning("Verification email could not be delivered for user %s", user.id)
        return jsonify({
            "message": "Account created. Email delivery is temporarily unavailable; request a new verification email later."
        }), 202
    return jsonify({
        "message": "Account created. Check your email for a verification link.",
        "email_sent": sent,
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
    user.last_login_at = _now()
    db.session.commit()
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
