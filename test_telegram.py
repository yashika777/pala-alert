

"""Manual integration test for Telegram delivery."""

import os

from dotenv import load_dotenv

from Backend.src.notify import send_telegram_text


def test_telegram_delivery():
    """Send a real Telegram message only when explicitly requested."""

    if os.getenv("RUN_TELEGRAM_INTEGRATION") != "1":
        import pytest
        pytest.skip("Set RUN_TELEGRAM_INTEGRATION=1 to run this test.")

    load_dotenv()

    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not chat_id:
        raise ValueError("TELEGRAM_CHAT_ID is missing from .env")

    send_telegram_text(
        chat_id=chat_id,
        text="Hello! Pala Alert Telegram integration is working.",
    )
