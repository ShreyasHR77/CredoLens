import requests
from flask import current_app


class EmailDeliveryError(Exception):
    pass


def send_transactional_email(recipient, subject, html_content, text_content):
    """Send email through Brevo's HTTPS API; no SMTP credentials are used."""
    api_key = current_app.config["BREVO_API_KEY"]
    sender_email = current_app.config["BREVO_SENDER_EMAIL"]
    if not api_key or not sender_email:
        current_app.logger.warning(
            "Brevo is not configured; transactional email was not sent."
        )
        return False

    payload = {
        "sender": {
            "name": current_app.config["BREVO_SENDER_NAME"],
            "email": sender_email,
        },
        "to": [{"email": recipient}],
        "subject": subject,
        "htmlContent": html_content,
        "textContent": text_content,
    }
    try:
        response = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "accept": "application/json",
                "api-key": api_key,
                "content-type": "application/json",
            },
            json=payload,
            timeout=(3.05, 10),
        )
        response.raise_for_status()
        return True
    except requests.RequestException as exc:
        current_app.logger.error("Brevo email delivery failed: %s", exc.__class__.__name__)
        raise EmailDeliveryError("Email delivery is temporarily unavailable.") from exc
