from unittest.mock import patch
from datetime import timedelta

from app.extensions import db
from app.models import User


def test_register_creates_unverified_user(client, app):
    with patch("app.blueprints.auth.routes._send_action_email", return_value=True):
        response = client.post("/api/v1/auth/register", json={
            "email": "Reader@example.com",
            "password": "a-strong-password-123",
        })
    assert response.status_code == 201
    with app.app_context():
        user = db.session.query(User).one()
        assert user.email == "reader@example.com"
        assert user.is_email_verified is False
        assert user.password_hash != "a-strong-password-123"


def test_login_requires_verified_email(client, app):
    with app.app_context():
        user = User(email="reader@example.com")
        user.set_password("a-strong-password-123")
        db.session.add(user)
        db.session.commit()
    response = client.post("/api/v1/auth/login", json={
        "email": "reader@example.com",
        "password": "a-strong-password-123",
    })
    assert response.status_code == 403


def test_login_and_logout_after_verification(client, app):
    with app.app_context():
        user = User(email="reader@example.com", is_email_verified=True)
        user.set_password("a-strong-password-123")
        db.session.add(user)
        db.session.commit()

    response = client.post("/api/v1/auth/login", json={
        "email": "reader@example.com",
        "password": "a-strong-password-123",
    })
    assert response.status_code == 200
    assert response.get_json()["user"]["email"] == "reader@example.com"
    assert client.get("/api/v1/auth/me").get_json()["user"] is not None

    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/me").get_json()["user"] is None


def test_verification_token_is_single_use(client, app):
    with app.app_context():
        user = User(email="reader@example.com")
        user.set_password("a-strong-password-123")
        db.session.add(user)
        db.session.flush()
        from app.blueprints.auth.routes import _new_token
        raw = _new_token(user, "email_verification", timedelta(hours=1))
        db.session.commit()

    first = client.post("/api/v1/auth/verify-email", json={"token": raw})
    second = client.post("/api/v1/auth/verify-email", json={"token": raw})
    assert first.status_code == 200
    assert second.status_code == 400


def test_forgot_password_does_not_reveal_account_existence(client):
    response = client.post("/api/v1/auth/forgot-password", json={
        "email": "nobody@example.com",
    })
    assert response.status_code == 200
    assert "If an active account" in response.get_json()["message"]


def test_password_reset_changes_password_and_consumes_token(client, app):
    with app.app_context():
        user = User(email="reader@example.com")
        user.set_password("old-password-123")
        db.session.add(user)
        db.session.flush()
        from app.blueprints.auth.routes import _new_token
        raw = _new_token(user, "password_reset", timedelta(minutes=15))
        db.session.commit()

    response = client.post("/api/v1/auth/reset-password", json={
        "token": raw,
        "password": "new-password-456",
    })
    assert response.status_code == 200
    with app.app_context():
        user = db.session.query(User).filter_by(email="reader@example.com").one()
        assert user.check_password("new-password-456")
        assert not user.check_password("old-password-123")

    replay = client.post("/api/v1/auth/reset-password", json={
        "token": raw,
        "password": "another-password-789",
    })
    assert replay.status_code == 400


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["database"] == "connected"

def test_email_otp_login(client, app):
    with app.app_context():
        user = User(email="reader@example.com", is_email_verified=True)
        user.set_password("a-strong-password-123")
        db.session.add(user)
        db.session.commit()

    with patch("app.blueprints.auth.routes.send_transactional_email", return_value=True), \
         patch("app.blueprints.auth.routes.secrets.randbelow", return_value=123456):
        sent = client.post("/api/v1/auth/otp/request", json={"email": "reader@example.com"})
    assert sent.status_code == 200

    verified = client.post("/api/v1/auth/otp/verify", json={
        "email": "reader@example.com", "code": "123456"
    })
    assert verified.status_code == 200
    assert verified.get_json()["user"]["email"] == "reader@example.com"
    assert client.get("/api/v1/auth/me").get_json()["user"] is not None


def test_email_otp_rejects_wrong_code_and_limits_attempts(client, app):
    with app.app_context():
        user = User(email="reader@example.com", is_email_verified=True)
        user.set_password("a-strong-password-123")
        db.session.add(user)
        db.session.commit()

    with patch("app.blueprints.auth.routes.send_transactional_email", return_value=True), \
         patch("app.blueprints.auth.routes.secrets.randbelow", return_value=123456):
        client.post("/api/v1/auth/otp/request", json={"email": "reader@example.com"})

    for _ in range(5):
        response = client.post("/api/v1/auth/otp/verify", json={
            "email": "reader@example.com", "code": "999999"
        })
        assert response.status_code == 400
    final = client.post("/api/v1/auth/otp/verify", json={
        "email": "reader@example.com", "code": "123456"
    })
    assert final.status_code == 400


def test_google_login_verifies_identity_and_creates_account(client):
    claims = {
        "email": "google-reader@example.com",
        "email_verified": True,
        "sub": "google-sub-123",
    }
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims):
        response = client.post("/api/v1/auth/google", json={"credential": "fake-google-token"})
    assert response.status_code == 200
    assert response.get_json()["user"]["email"] == "google-reader@example.com"
    assert client.get("/api/v1/auth/me").get_json()["user"] is not None



def test_admin_login_activity_is_restricted_and_records_login(client, app):
    with app.app_context():
        admin = User(email="admin@example.com", is_email_verified=True, is_admin=True)
        admin.set_password("a-strong-password-123")
        reader = User(email="reader@example.com", is_email_verified=True)
        reader.set_password("another-strong-password-456")
        db.session.add_all([admin, reader])
        db.session.commit()

    assert client.get("/api/v1/auth/admin/login-activity").status_code == 401
    denied = client.post("/api/v1/auth/login", json={
        "email": "reader@example.com", "password": "another-strong-password-456"
    })
    assert denied.status_code == 200
    assert client.get("/api/v1/auth/admin/login-activity").status_code == 403

    client.post("/api/v1/auth/logout")
    signed_in = client.post("/api/v1/auth/login", json={
        "email": "admin@example.com", "password": "a-strong-password-123"
    })
    assert signed_in.status_code == 200
    response = client.get("/api/v1/auth/admin/login-activity")
    assert response.status_code == 200
    payload = response.get_json()
    assert {item["email"] for item in payload["users"]} == {"admin@example.com", "reader@example.com"}
    assert payload["login_activity"][0]["method"] == "password"
    assert "password_hash" not in payload["users"][0]
