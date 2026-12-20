
"""Scheduled frost-alert Lambda handler."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Any

from Backend.src.db import (
    get_alert,
    get_fields,
    list_farmers,
    save_alert,
)
from Backend.src.pipeline import evaluate_farmer, should_send
from Backend.src.notify import send_alert_with_audio

logger = logging.getLogger()
logger.setLevel(logging.INFO)

IST = ZoneInfo("Asia/Kolkata")


def lambda_handler(
    event: dict[str, Any],
    context: Any,
) -> dict[str, Any]:
    """Evaluate every farmer and send deduplicated frost alerts."""

    run_type = str(event.get("run", "evening")).lower()

    if run_type not in ("evening", "night"):
        logger.warning(
            "Invalid scheduled run",
            extra={"run": run_type},
        )
        raise ValueError("run must be 'evening' or 'night'")

    now_ist = datetime.now(IST)
    night_date = (
    now_ist - timedelta(days=1)
    ).date().isoformat() if now_ist.hour < 12 else now_ist.date().isoformat()

    summary = {
        "run": run_type,
        "night_date": night_date,
        "farmers_processed": 0,
        "alerts_sent": 0,
        "alerts_skipped": 0,
        "errors": 0,
    }

    logger.info(
        "Scheduled frost evaluation started",
        extra={
            "run": run_type,
            "night_date": night_date,
        },
    )

    try:
        farmers = list_farmers()
    except Exception:
        logger.exception("Unable to retrieve farmers")
        raise

    for farmer in farmers:
        farmer_id = farmer.get("farmer_id", "unknown")

        try:
            fields = get_fields(farmer_id)

            if not fields:
                summary["alerts_skipped"] += 1
                logger.info(
                    "Farmer has no registered fields",
                    extra={"farmer_id": farmer_id},
                )
                continue

            result = evaluate_farmer(
                farmer=farmer,
                fields=fields,
                now_ist=now_ist,
            )

            summary["farmers_processed"] += 1

            current_level = int(result["highest_level"])

            previous_alert = get_alert(
                farmer_id=farmer_id,
                night_date=night_date,
            )

            previous_level = int(
                previous_alert.get("max_level_sent", 0)
                if previous_alert else 0
            )

            if not should_send(current_level, previous_level):
                summary["alerts_skipped"] += 1

                logger.info(
                    "Alert skipped: no new risk escalation",
                    extra={
                        "farmer_id": farmer_id,
                        "current_level": current_level,
                        "previous_level": previous_level,
                    },
                )
                continue

            chat_id = farmer.get("telegram_chat_id")

            if not chat_id:
                summary["alerts_skipped"] += 1

                logger.warning(
                    "Farmer has no linked Telegram chat",
                    extra={"farmer_id": farmer_id},
                )
                continue

            message = result["message"]

            delivery = send_alert_with_audio(
                chat_id=str(chat_id),
                text=message["text"],
                speech_text=message["speech_text"],
            )

            if delivery.get("text_sent") or delivery.get("audio_sent"):
                save_alert(
                    farmer_id=farmer_id,
                    night_date=night_date,
                    max_level_sent=max(
                        current_level,
                        previous_level,
                    ),
                    last_sent_at=datetime.now(IST).isoformat(),
                    last_message=message["text"],
                )

                summary["alerts_sent"] += 1

                logger.info(
                    "Frost alert delivered",
                    extra={
                        "farmer_id": farmer_id,
                        "risk_level": current_level,
                        "delivery": delivery,
                    },
                )

            else:
                summary["errors"] += 1

                logger.error(
                    "Both alert delivery methods failed",
                    extra={"farmer_id": farmer_id},
                )

        except Exception:
            summary["errors"] += 1

            logger.exception(
                "Farmer evaluation failed",
                extra={"farmer_id": farmer_id},
            )

            # Continue processing other farmers.
            continue

    logger.info(
        "Scheduled frost evaluation completed",
        extra={"summary": summary},
    )

    return {
        "statusCode": 200 if summary["errors"] == 0 else 207,
        "body": summary,
    }
