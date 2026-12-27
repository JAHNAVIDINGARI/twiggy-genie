"""Sends email through Brevo's web API. Hosts often block the usual mail ports, but not this."""

import logging

import httpx2

from app.config import Settings

URL = "https://api.brevo.com/v3/smtp/email"
logger = logging.getLogger(__name__)


async def send(settings: Settings, to: str, subject: str, text: str) -> None:
    """Send plain text. Runs after the response, so a failure is logged, not raised."""
    if not settings.email_api_key:
        # Reached in development only: elsewhere, email_enabled is checked first.
        logger.info("Email is not set up. This would have been sent:\n%s", text)
        return
    message = {
        "sender": {"name": "Twiggy Genie", "email": settings.email_from},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }
    try:
        async with httpx2.AsyncClient(timeout=10) as http:
            headers = {"api-key": settings.email_api_key.get_secret_value()}
            response = await http.post(URL, json=message, headers=headers)
            response.raise_for_status()
    except httpx2.HTTPStatusError as error:
        # The body can repeat the address, so only the status is logged.
        logger.error("Email was refused", extra={"status_code": error.response.status_code})
    except httpx2.HTTPError as error:
        logger.error("Email could not be sent", extra={"error_type": type(error).__name__})
