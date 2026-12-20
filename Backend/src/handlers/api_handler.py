
"""API Gateway Lambda handler for Pala Alert."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from Backend.src.db import (
    add_field,
    create_farmer,
    delete_field,
    get_farmer,
    get_fields,
)
from Backend.src.pipeline import evaluate_farmer
from Backend.src.notify import send_alert_with_audio
from Backend.src.risk import CROP_CONFIG

logger = logging.getLogger()
logger.setLevel(logging.INFO)

IST = ZoneInfo("Asia/Kolkata")


def response(
    status_code: int,
    data: dict[str, Any],
) -> dict[str, Any]:
    """Create a consistent API Gateway JSON response."""

    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": os.getenv(
                "CORS_ALLOW_ORIGIN", "*"
            ),
            "Access-Control-Allow-Headers": (
                "Content-Type,Authorization"
            ),
            "Access-Control-Allow-Methods": (
                "GET,POST,DELETE,OPTIONS"
            ),
        },
        "body": json.dumps(data, default=str),
    }


def parse_body(event: dict[str, Any]) -> dict[str, Any]:
    """Parse and validate a JSON request body."""

    raw_body = event.get("body")

    if raw_body is None:
        return {}

    if event.get("isBase64Encoded"):
        raw_body = base64.b64decode(raw_body).decode("utf-8")

    if isinstance(raw_body, dict):
        return raw_body

    if not isinstance(raw_body, str):
        raise ValueError("Request body must be JSON.")

    try:
        body = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON request body.") from exc

    if not isinstance(body, dict):
        raise ValueError("JSON body must be an object.")

    return body


def validate_farmer(data: dict[str, Any]) -> dict[str, Any]:
    """Validate farmer registration data."""

    name = data.get("name")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("name is required.")

    language = data.get("language", "hi")

    if language not in ("hi", "en"):
        raise ValueError("language must be 'hi' or 'en'.")

    try:
        labour_units = int(data.get("labour_units", 3))
    except (TypeError, ValueError) as exc:
        raise ValueError("labour_units must be an integer.") from exc

    if labour_units < 0 or labour_units > 100:
        raise ValueError("labour_units must be between 0 and 100.")

    return {
        "name": name.strip(),
        "language": language,
        "labour_units": labour_units,
    }



def validate_field(data: dict[str, Any]) -> dict[str, Any]:
    """Validate field data before storing it."""

    required = (
        "name",
        "lat",
        "lon",
        "crop",
        "stage",
        "area_acres",
    )

    missing = [key for key in required if key not in data]

    if missing:
        raise ValueError(
            "Missing field properties: " + ", ".join(missing)
        )

    name = data["name"]

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Field name must be a non-empty string.")

    try:
        lat = float(data["lat"])
        lon = float(data["lon"])
        area = float(data["area_acres"])
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "lat, lon and area_acres must be numeric."
        ) from exc

    if not -90 <= lat <= 90:
        raise ValueError("Latitude must be between -90 and 90.")

    if not -180 <= lon <= 180:
        raise ValueError("Longitude must be between -180 and 180.")

    if area <= 0:
        raise ValueError("Field area must be greater than zero.")

    crop = str(data["crop"]).lower()
    stage = str(data["stage"]).lower()

    if crop not in CROP_CONFIG:
        raise ValueError(f"Unsupported crop: {crop}")

    if stage not in CROP_CONFIG[crop]["stages"]:
        raise ValueError(
            f"Unsupported stage '{stage}' for crop '{crop}'."
        )

    low_lying = data.get("low_lying", False)

    if not isinstance(low_lying, bool):
        raise ValueError("low_lying must be true or false.")

    return {
        "name": name.strip(),
        "lat": lat,
        "lon": lon,
        "crop": crop,
        "stage": stage,
        "area_acres": area,
        "low_lying": low_lying,
    }



def get_request_details(
    event: dict[str, Any],
) -> tuple[str, str]:
    """Extract HTTP method and path from API Gateway events."""

    request_context = event.get("requestContext", {})
    http = request_context.get("http", {})

    method = (
        http.get("method")
        or event.get("httpMethod")
        or "GET"
    ).upper()

    path = (
        event.get("rawPath")
        or event.get("path")
        or "/"
    )

    return method, path.rstrip("/") or "/"


def lambda_handler(
    event: dict[str, Any],
    context: Any,
) -> dict[str, Any]:
    """Route API Gateway requests."""

    try:
        method, path = get_request_details(event)

        logger.info(
            "API request received",
            extra={
                "method": method,
                "path": path,
            },
        )

        if method == "OPTIONS":
            return response(200, {"ok": True})

        body = parse_body(event)

        # POST /farmers
        if method == "POST" and path == "/farmers":
            farmer_data = validate_farmer(body)
            farmer = create_farmer(farmer_data)

            logger.info(
                "Farmer registered",
                extra={"farmer_id": farmer["farmer_id"]},
            )

            return response(201, {
                "ok": True,
                "farmer": farmer,
            })

        # POST /farmers/{id}/fields
        match = re.fullmatch(
            r"/farmers/([^/]+)/fields",
            path,
        )

        if method == "POST" and match:
            farmer_id = match.group(1)

            if not get_farmer(farmer_id):
                return response(404, {
                    "ok": False,
                    "error": "Farmer not found.",
                })

            field_data = validate_field(body)
            field = add_field(farmer_id, field_data)

            return response(201, {
                "ok": True,
                "field": field,
            })

        # DELETE /farmers/{id}/fields/{field_id}
        match = re.fullmatch(
            r"/farmers/([^/]+)/fields/([^/]+)",
            path,
        )

        if method == "DELETE" and match:
            farmer_id, field_id = match.groups()

            if not get_farmer(farmer_id):
                return response(404, {
                    "ok": False,
                    "error": "Farmer not found.",
                })

            fields = get_fields(farmer_id)

            if not any(
                field.get("field_id") == field_id
                for field in fields
            ):
                return response(404, {
                    "ok": False,
                    "error": "Field not found.",
                })

            delete_field(farmer_id, field_id)

            return response(200, {
                "ok": True,
                "message": "Field deleted.",
            })

        # GET /farmers/{id}
        match = re.fullmatch(
            r"/farmers/([^/]+)",
            path,
        )

        if method == "GET" and match:
            farmer_id = match.group(1)
            farmer = get_farmer(farmer_id)

            if not farmer:
                return response(404, {
                    "ok": False,
                    "error": "Farmer not found.",
                })

            return response(200, {
                "ok": True,
                "farmer": farmer,
                "fields": get_fields(farmer_id),
            })

        # GET /farmers/{id}/status
        match = re.fullmatch(
            r"/farmers/([^/]+)/status",
            path,
        )

        if method == "GET" and match:
            farmer_id = match.group(1)
            farmer = get_farmer(farmer_id)

            if not farmer:
                return response(404, {
                    "ok": False,
                    "error": "Farmer not found.",
                })

            fields = get_fields(farmer_id)

            if not fields:
                return response(409, {
                    "ok": False,
                    "error": "Farmer has no registered fields.",
                })

            result = evaluate_farmer(
                farmer=farmer,
                fields=fields,
                now_ist=datetime.now(IST),
            )

            return response(200, {
                "ok": True,
                "status": result,
            })

        # POST /farmers/{id}/simulate
        match = re.fullmatch(
            r"/farmers/([^/]+)/simulate",
            path,
        )

        if method == "POST" and match:
            farmer_id = match.group(1)
            farmer = get_farmer(farmer_id)

            if not farmer:
                return response(404, {
                    "ok": False,
                    "error": "Farmer not found.",
                })

            fields = get_fields(farmer_id)

            if not fields:
                return response(409, {
                    "ok": False,
                    "error": "Farmer has no registered fields.",
                })

            override = body.get("override")

            if not isinstance(override, dict):
                raise ValueError(
                    "override must be an object containing "
                    "min_temp, cloud and wind."
                )

            try:
                override = {
                    "min_temp": float(override["min_temp"]),
                    "cloud": float(override["cloud"]),
                    "wind": float(override["wind"]),
                }
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    "override requires numeric min_temp, cloud and wind."
                ) from exc

            if not 0 <= override["cloud"] <= 100:
                raise ValueError("cloud must be between 0 and 100.")

            if override["wind"] < 0:
                raise ValueError("wind cannot be negative.")

            result = evaluate_farmer(
                farmer=farmer,
                fields=fields,
                now_ist=datetime.now(IST),
                override=override,
            )

            delivery = None

            if body.get("send", False):
                if not isinstance(body["send"], bool):
                    raise ValueError("send must be true or false.")

                chat_id = farmer.get("telegram_chat_id")

                if not chat_id:
                    return response(409, {
                        "ok": False,
                        "error": "Farmer has no linked Telegram chat.",
                    })

                delivery = send_alert_with_audio(
                    chat_id=str(chat_id),
                    text=result["message"]["text"],
                    speech_text=result["message"]["speech_text"],
                )

            return response(200, {
                "ok": True,
                "simulated": True,
                "result": result,
                "delivery": delivery,
            })

        return response(404, {
            "ok": False,
            "error": "Endpoint not found.",
        })

    except ValueError as exc:
        logger.warning(
            "Invalid API request",
            extra={"error": str(exc)},
        )
        return response(400, {
            "ok": False,
            "error": str(exc),
        })

    except Exception:
        logger.exception("API handler failed")
        return response(500, {
            "ok": False,
            "error": "Internal server error.",
        })
