
"""DynamoDB helpers for Pala Alert."""

from __future__ import annotations

import logging
import os
from decimal import Decimal
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)

_dynamodb = None


def to_dynamodb(value: Any) -> Any:
    """Convert Python floats recursively to DynamoDB-compatible Decimal."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: to_dynamodb(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_dynamodb(item) for item in value]
    if isinstance(value, tuple):
        return [to_dynamodb(item) for item in value]
    return value


def from_dynamodb(value: Any) -> Any:
    """Convert DynamoDB Decimal values recursively to int or float."""
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    if isinstance(value, dict):
        return {key: from_dynamodb(item) for key, item in value.items()}
    if isinstance(value, list):
        return [from_dynamodb(item) for item in value]
    return value


def _get_resource():
    """Create the DynamoDB resource only when first needed."""
    global _dynamodb

    if _dynamodb is None:
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is required for DynamoDB operations."
            ) from exc

        _dynamodb = boto3.resource("dynamodb")

    return _dynamodb


def _get_table(environment_name: str):
    """Get a DynamoDB table using its environment variable."""
    table_name = os.getenv(environment_name)

    if not table_name:
        raise RuntimeError(
            f"Missing required environment variable: {environment_name}"
        )

    return _get_resource().Table(table_name)


def _handle_db_error(operation: str, exc: Exception) -> None:
    """Log a database error and raise a consistent application error."""
    logger.exception("DynamoDB operation failed: %s", operation)
    raise RuntimeError(f"DynamoDB operation failed: {operation}") from exc


# -------------------------------------------------------------------
# Farmers
# -------------------------------------------------------------------

def create_farmer(farmer: dict[str, Any]) -> dict[str, Any]:
    """Create a farmer record and return the stored item."""
    item = dict(farmer)

    item.setdefault("farmer_id", uuid4().hex[:8])
    item.setdefault("language", "hi")
    item.setdefault("labour_units", 3)
    item.setdefault("telegram_chat_id", None)

    try:
        _get_table("FARMERS_TABLE").put_item(
            Item=to_dynamodb(item)
        )
        return item
    except Exception as exc:
        _handle_db_error("create farmer", exc)


def get_farmer(farmer_id: str) -> dict[str, Any] | None:
    """Retrieve a farmer by farmer_id."""
    try:
        response = _get_table("FARMERS_TABLE").get_item(
            Key={"farmer_id": farmer_id}
        )
        item = response.get("Item")
        return from_dynamodb(item) if item else None
    except Exception as exc:
        _handle_db_error("get farmer", exc)


def update_farmer_chat_id(
    farmer_id: str,
    telegram_chat_id: str | int,
) -> None:
    """Save the Telegram chat ID for a farmer."""
    try:
        _get_table("FARMERS_TABLE").update_item(
            Key={"farmer_id": farmer_id},
            UpdateExpression="SET telegram_chat_id = :chat_id",
            ExpressionAttributeValues={
                ":chat_id": str(telegram_chat_id)
            },
        )
    except Exception as exc:
        _handle_db_error("update farmer Telegram chat ID", exc)


# -------------------------------------------------------------------
# Fields
# -------------------------------------------------------------------

def add_field(
    farmer_id: str,
    field: dict[str, Any],
) -> dict[str, Any]:
    """Add a field belonging to a farmer."""
    item = dict(field)

    item["farmer_id"] = farmer_id
    item.setdefault("field_id", uuid4().hex[:8])

    try:
        _get_table("FIELDS_TABLE").put_item(
            Item=to_dynamodb(item)
        )
        return item
    except Exception as exc:
        _handle_db_error("add field", exc)


def get_fields(farmer_id: str) -> list[dict[str, Any]]:
    """Retrieve all fields belonging to a farmer."""
    try:
        from boto3.dynamodb.conditions import Key

        response = _get_table("FIELDS_TABLE").query(
            KeyConditionExpression=Key("farmer_id").eq(farmer_id)
        )

        items = response.get("Items", [])

        while "LastEvaluatedKey" in response:
            response = _get_table("FIELDS_TABLE").query(
                KeyConditionExpression=Key("farmer_id").eq(farmer_id),
                ExclusiveStartKey=response["LastEvaluatedKey"],
            )
            items.extend(response.get("Items", []))

        return from_dynamodb(items)
    except Exception as exc:
        _handle_db_error("get fields", exc)


def delete_field(farmer_id: str, field_id: str) -> None:
    """Delete a field using its farmer_id and field_id."""
    try:
        _get_table("FIELDS_TABLE").delete_item(
            Key={
                "farmer_id": farmer_id,
                "field_id": field_id,
            }
        )
    except Exception as exc:
        _handle_db_error("delete field", exc)


# -------------------------------------------------------------------
# Alerts
# -------------------------------------------------------------------

def get_alert(
    farmer_id: str,
    night_date: str,
) -> dict[str, Any] | None:
    """Retrieve the alert record for a farmer and night."""
    try:
        response = _get_table("ALERTS_TABLE").get_item(
            Key={
                "farmer_id": farmer_id,
                "night_date": night_date,
            }
        )
        item = response.get("Item")
        return from_dynamodb(item) if item else None
    except Exception as exc:
        _handle_db_error("get alert", exc)


def save_alert(
    farmer_id: str,
    night_date: str,
    max_level_sent: int,
    last_sent_at: str,
    last_message: str,
) -> dict[str, Any]:
    """Create or replace the alert record for a farmer and night."""
    item = {
        "farmer_id": farmer_id,
        "night_date": night_date,
        "max_level_sent": max_level_sent,
        "last_sent_at": last_sent_at,
        "last_message": last_message,
    }

    try:
        _get_table("ALERTS_TABLE").put_item(
            Item=to_dynamodb(item)
        )
        return item
    except Exception as exc:
        _handle_db_error("save alert", exc)
        
def list_farmers() -> list[dict[str, Any]]:
    """Retrieve all registered farmers from DynamoDB."""
    try:
        table = _get_table("FARMERS_TABLE")
        response = table.scan()
        items = response.get("Items", [])

        while "LastEvaluatedKey" in response:
            response = table.scan(
                ExclusiveStartKey=response["LastEvaluatedKey"]
            )
            items.extend(response.get("Items", []))

        return from_dynamodb(items)

    except Exception as exc:
        _handle_db_error("list farmers", exc)


def get_farmer_by_chat_id(
    telegram_chat_id: str | int,
) -> dict[str, Any] | None:
    """Find a farmer using their linked Telegram chat ID."""
    chat_id = str(telegram_chat_id)

    for farmer in list_farmers():
        if str(farmer.get("telegram_chat_id")) == chat_id:
            return farmer

    return None
