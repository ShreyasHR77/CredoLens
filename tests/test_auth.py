from unittest.mock import patch

from app.extensions import db
from app.models import AuthToken, User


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


def test_verification_token_is_single_use(client, app):
    with app.app_context():
        user = User(email="reader@example.com")
        user.set_password("a-strong-password-123")
        db.session.add(user)
        db.session.flush()
        from app.blueprints.auth.routes import _new_token
        from datetime import timedelta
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


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["database"] == "connected"
