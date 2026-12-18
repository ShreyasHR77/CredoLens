import pytest

from app import create_app
from app.extensions import db


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret-key-that-is-long-enough"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    BREVO_API_KEY = ""
    BREVO_SENDER_EMAIL = ""
    BREVO_SENDER_NAME = "CredoLens"
    APP_BASE_URL = "http://localhost:5000"
    PASSWORD_RESET_MINUTES = 30
    EMAIL_VERIFICATION_HOURS = 24
    GOOGLE_CLIENT_ID = "test-google-client-id"
    EMAIL_OTP_MINUTES = 5
    EMAIL_OTP_RESEND_SECONDS = 60
    EMAIL_OTP_MAX_ATTEMPTS = 5
    AUTH_RATE_LIMIT = "100 per minute"
    ALLOWED_ORIGINS = []
    MAX_REQUEST_BYTES = 1024 * 1024


@pytest.fixture()
def app():
    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()
