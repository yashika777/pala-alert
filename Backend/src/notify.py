
"""Notification services for Pala Alert."""

from __future__ import annotations

import json
import logging
import os
import uuid
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)

TELEGRAM_TIMEOUT = 10
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
POLLY_FALLBACK_REGION = "us-east-1"
PRESIGNED_URL_EXPIRY = 3600


def _telegram_request(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Send a JSON request to the Telegram Bot API."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured.")

    url = f"https://api.telegram.org/bot{token}/{method}"

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=TELEGRAM_TIMEOUT) as response:
            result = json.loads(response.read().decode("utf-8"))

        if not result.get("ok"):
            raise RuntimeError(f"Telegram {method} request failed.")

        return result

    except HTTPError as exc:
        # Do not log the URL: it contains the bot token.
        logger.error("Telegram API returned HTTP status %s.", exc.code)
        raise RuntimeError("Telegram API request failed.") from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        logger.error("Telegram %s request could not be completed.", method)
        raise RuntimeError("Telegram API request failed.") from exc


def send_telegram_text(chat_id: str | int, text: str) -> dict[str, Any]:
    """Send a text message to a Telegram chat."""
    if not text.strip():
        raise ValueError("Telegram message cannot be empty.")

    return _telegram_request(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
        },
    )


def send_telegram_audio(
    chat_id: str | int, audio_url: str
) -> dict[str, Any]:
    """Send audio from a publicly accessible, time-limited URL."""
    if not audio_url.strip():
        raise ValueError("Audio URL cannot be empty.")

    return _telegram_request(
        "sendAudio",
        {
            "chat_id": chat_id,
            "audio": audio_url,
        },
    )


def synthesize_hindi(text: str) -> bytes:
    """Convert Hindi text into MP3 bytes using Amazon Polly."""
    if not text.strip():
        raise ValueError("Text for speech synthesis cannot be empty.")

    regions = list(dict.fromkeys([AWS_REGION, POLLY_FALLBACK_REGION]))

    last_error: Exception | None = None

    # Try Kajal Neural in the Lambda region, then us-east-1.
    for region in regions:
        try:
            polly = boto3.client("polly", region_name=region)

            response = polly.synthesize_speech(
                Text=text,
                TextType="text",
                OutputFormat="mp3",
                VoiceId="Kajal",
                Engine="neural",
                LanguageCode="hi-IN",
            )

            audio_stream = response.get("AudioStream")
            if audio_stream is None:
                raise RuntimeError("Polly returned no audio stream.")

            with audio_stream:
                audio_bytes = audio_stream.read()

            if not audio_bytes:
                raise RuntimeError("Polly returned empty audio.")

            logger.info("Hindi speech synthesized using Kajal in %s.", region)
            return audio_bytes

        except (ClientError, BotoCoreError, RuntimeError) as exc:
            last_error = exc
            logger.warning(
                "Kajal Neural synthesis unavailable in region %s.", region
            )

    # Final fallback: Aditi Standard in us-east-1.
    try:
        polly = boto3.client(
            "polly", region_name=POLLY_FALLBACK_REGION
        )

        response = polly.synthesize_speech(
            Text=text,
            TextType="text",
            OutputFormat="mp3",
            VoiceId="Aditi",
            Engine="standard",
            LanguageCode="hi-IN",
        )

        audio_stream = response.get("AudioStream")
        if audio_stream is None:
            raise RuntimeError("Polly returned no audio stream.")

        with audio_stream:
            audio_bytes = audio_stream.read()

        if not audio_bytes:
            raise RuntimeError("Polly returned empty audio.")

        logger.info("Hindi speech synthesized using Aditi Standard.")
        return audio_bytes

    except (ClientError, BotoCoreError, RuntimeError) as exc:
        logger.exception("All Polly voice options failed.")
        raise RuntimeError("Hindi speech synthesis failed.") from (
            last_error or exc
        )


def upload_audio_and_get_url(audio_bytes: bytes) -> str:
    """Upload MP3 bytes to a private S3 bucket and return a 1-hour URL."""
    bucket = os.getenv("AUDIO_BUCKET")
    if not bucket:
        raise RuntimeError("AUDIO_BUCKET is not configured.")

    if not audio_bytes:
        raise ValueError("Cannot upload empty audio.")

    object_key = f"alerts/{uuid.uuid4().hex}.mp3"

    try:
        s3 = boto3.client("s3", region_name=AWS_REGION)

        s3.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=audio_bytes,
            ContentType="audio/mpeg",
            ServerSideEncryption="AES256",
        )

        url = s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": bucket,
                "Key": object_key,
            },
            ExpiresIn=PRESIGNED_URL_EXPIRY,
        )

        return url

    except (ClientError, BotoCoreError) as exc:
        logger.exception("Could not upload or create audio URL.")
        raise RuntimeError("Audio upload failed.") from exc


def translate_text(text: str, target_lang: str) -> str:
    """Translate text using Amazon Translate with automatic source detection."""
    if not text.strip():
        raise ValueError("Text to translate cannot be empty.")

    if not target_lang.strip():
        raise ValueError("Target language is required.")

    try:
        translate = boto3.client("translate", region_name=AWS_REGION)

        response = translate.translate_text(
            Text=text,
            SourceLanguageCode="auto",
            TargetLanguageCode=target_lang,
        )

        return response["TranslatedText"]

    except (ClientError, BotoCoreError, KeyError) as exc:
        logger.exception("Amazon Translate request failed.")
        raise RuntimeError("Text translation failed.") from exc


def send_alert_with_audio(
    chat_id: str | int,
    text: str,
    speech_text: str,
) -> dict[str, bool]:
    """
    Send the text alert first, then attempt audio delivery.

    Audio failure never prevents the text alert from being sent.
    """
    result = {
        "text_sent": False,
        "audio_sent": False,
    }

    # Send text independently of the audio workflow.
    try:
        send_telegram_text(chat_id, text)
        result["text_sent"] = True
    except (RuntimeError, ValueError):
        logger.exception("Could not send Telegram text alert.")

    # Attempt audio only after the text attempt.
    try:
        audio_bytes = synthesize_hindi(speech_text)
        audio_url = upload_audio_and_get_url(audio_bytes)
        send_telegram_audio(chat_id, audio_url)
        result["audio_sent"] = True

    except (RuntimeError, ValueError):
        logger.exception(
            "Audio delivery failed; text delivery was attempted separately."
        )

    return result
