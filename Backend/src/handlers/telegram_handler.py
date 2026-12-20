
"""Telegram webhook Lambda handler for Pala Alert."""

from __future__ import annotations

import hmac
import logging
import os
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from Backend.src.db import (
    get_farmer_by_chat_id,
    get_fields,
    update_farmer_chat_id,
)
from Backend.src.pipeline import evaluate_farmer
from Backend.src.notify import send_telegram_text

logger = logging.getLogger()
logger.setLevel(logging.INFO)

IST = ZoneInfo("Asia/Kolkata")


def get_header(
    headers: dict[str, Any],
    name: str,
) -> str | None:
    """Read a header without depending on its letter casing."""

    for key, value in headers.items():
        if key.lower() == name.lower():
            return str(value)

    return None


def telegram_response(
    status_code: int,
    message: str,
) -> dict[str, Any]:
    """Create a webhook response."""

    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
        },
        "body": message,
    }


def lambda_handler(
    event: dict[str, Any],
    context: Any,
) -> dict[str, Any]:
    """Process Telegram webhook updates."""

    expected_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET")

    if not expected_secret:
        logger.error("Telegram webhook secret is not configured")
        return telegram_response(500, "Webhook not configured.")

    headers = event.get("headers") or {}

    received_secret = get_header(
        headers,
        "X-Telegram-Bot-Api-Secret-Token",
    )

    if not received_secret or not hmac.compare_digest(
        received_secret,
        expected_secret,
    ):
        logger.warning("Rejected Telegram webhook: invalid secret")
        return telegram_response(403, "Forbidden.")

    try:
        update = event.get("body", {})

        if isinstance(update, str):
            import json
            update = json.loads(update)

        if not isinstance(update, dict):
            return telegram_response(400, "Invalid update.")

        message = update.get("message", {})
        chat = message.get("chat", {})
        chat_id = chat.get("id")
        text = str(message.get("text", "")).strip()

        if not chat_id or not text:
            return telegram_response(200, "Ignored.")

        # /start FARMER_ID
        if text.startswith("/start"):
            parts = text.split(maxsplit=1)

            if len(parts) != 2 or not parts[1].strip():
                send_telegram_text(
                    chat_id,
                    "Welcome to Pala Alert!\n"
                    "Please register using /start FARMER_ID.",
                )
                return telegram_response(200, "Missing farmer ID.")

            farmer_id = parts[1].strip()

            from Backend.src.db import get_farmer

            farmer = get_farmer(farmer_id)

            if not farmer:
                send_telegram_text(
                    chat_id,
                    "Farmer ID not found. Please check your ID.",
                )
                return telegram_response(200, "Farmer not found.")

            update_farmer_chat_id(
                farmer_id=farmer_id,
                telegram_chat_id=chat_id,
            )

            send_telegram_text(
                chat_id,
                f"Namaste {farmer.get('name', 'Farmer')}!\n"
                "Your Pala Alert account is now connected.\n"
                "Send /status to check your frost risk.",
            )

            logger.info(
                "Telegram account linked",
                extra={"farmer_id": farmer_id},
            )

            return telegram_response(200, "Farmer linked.")

        # /status
        if text.split()[0].split("@")[0] == "/status":
            farmer = get_farmer_by_chat_id(chat_id)

            if not farmer:
                send_telegram_text(
                    chat_id,
                    "Your Telegram account is not linked.\n"
                    "Use /start FARMER_ID first.",
                )
                return telegram_response(200, "Account not linked.")

            farmer_id = farmer["farmer_id"]
            fields = get_fields(farmer_id)

            if not fields:
                send_telegram_text(
                    chat_id,
                    "No fields are registered in your account yet.",
                )
                return telegram_response(200, "No fields.")

            result = evaluate_farmer(
                farmer=farmer,
                fields=fields,
                now_ist=datetime.now(IST),
            )

            status_message = (
                "PALA ALERT - CURRENT STATUS\n\n"
                f"Risk: {result['highest_level_name']}\n"
                f"Lowest forecast temperature: "
                f"{result['forecast']['min_temp']}°C\n"
                f"Fields evaluated: {len(result['fields'])}\n"
                f"Fields selected for protection: "
                f"{len(result['plan']['protect'])}\n"
                f"Fields skipped: {len(result['plan']['skipped'])}\n\n"
                "Stay prepared and follow the recommended actions."
            )

            send_telegram_text(
                chat_id,
                status_message,
            )

            logger.info(
                "Telegram status delivered",
                extra={"farmer_id": farmer_id},
            )

            return telegram_response(200, "Status sent.")

        send_telegram_text(
            chat_id,
            "Unknown command.\n"
            "Available commands:\n"
            "/start FARMER_ID\n"
            "/status",
        )

        return telegram_response(200, "Unknown command.")

    except Exception:
        logger.exception("Telegram webhook processing failed")
        return telegram_response(500, "Internal server error.")
