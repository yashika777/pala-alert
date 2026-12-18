
"""Build farmer-friendly frost alerts in English and Hindi."""

from typing import Any


TEMPLATES = {
    "en": {
        "greeting": "Namaste {name} ji.",
        "risk": "Frost risk tonight.",
        "temperature": "The temperature may fall to {temp} degree{plural} around {hour}.",
        "first": "Protect first: {field}.",
        "next": "Next: {field}.",
        "skipped": "Not enough labour tonight for: {field}.",
        "again": "I will check again at 9 PM.",
    },
    "hi": {
        "greeting": "नमस्ते {name} जी।",
        "risk": "आज रात पाला पड़ने का खतरा है।",
        "temperature": "सुबह करीब {hour} बजे तापमान {temp} डिग्री तक गिर सकता है।",
        "first": "सबसे पहले {field} बचाइए:",
        "next": "फिर {field}:",
        "skipped": "{field} के लिए आज रात मज़दूर कम हैं।",
        "again": "रात 9 बजे फिर से जाँच की जाएगी।",
    },
}


def _get_field_name(item: dict[str, Any]) -> str:
    """Get a field's display name from a planner item."""
    field = item.get("field", {})
    if isinstance(field, dict):
        return str(field.get("name", "Unnamed field"))
    return str(field)


def _format_hour(hour: str) -> str:
    """Convert a 24-hour time such as 05:00 to 5 AM."""
    try:
        from datetime import datetime

        return datetime.strptime(hour, "%H:%M").strftime("%I %p").lstrip("0")
    except (TypeError, ValueError):
        return str(hour)


def build_alert(
    farmer: dict[str, Any],
    result: dict[str, Any],
    lang: str,
) -> dict[str, str]:
    """
    Build an alert in English or Hindi.

    Expected result keys:
        min_temp: forecast minimum temperature in Celsius
        min_hour: time of minimum temperature, e.g. "05:00"
        protect: list of planner items, each with field and action
        skipped: list of planner items, each with field

    Returns:
        A dictionary containing text and speech_text.
    """
    language = lang.lower().strip()

    if language not in TEMPLATES:
        raise ValueError("Language must be 'en' or 'hi'.")

    template = TEMPLATES[language]

    name = str(farmer.get("name", "Farmer")).strip()
    min_temp = result["min_temp"]
    min_hour = _format_hour(result["min_hour"])

    if language == "en":
        temp_text = str(min_temp)
        plural = "" if float(min_temp) == 1 else "s"
        temperature_line = template["temperature"].format(
            temp=temp_text,
            plural=plural,
            hour=min_hour,
        )
    else:
        hindi_hour = min_hour.replace(" AM", "").replace(" PM", "")
        temperature_line = template["temperature"].format(
            temp=min_temp,
            hour=hindi_hour,
        )

    parts = [
        template["greeting"].format(name=name),
        template["risk"],
        temperature_line,
    ]

    protected = result.get("protect", [])
    skipped = result.get("skipped", [])

    for index, item in enumerate(protected):
        field_name = _get_field_name(item)
        action = str(item.get("action", "")).strip()

        if index == 0:
            line = template["first"].format(field=field_name)
        else:
            line = template["next"].format(field=field_name)

        if action:
            line += f" {action}"

        parts.append(line)

    for item in skipped:
        field_name = _get_field_name(item)
        parts.append(template["skipped"].format(field=field_name))

    parts.append(template["again"])

    message = " ".join(parts)

    speech_text = message

    return {
        "text": message,
        "speech_text": speech_text,
    }
