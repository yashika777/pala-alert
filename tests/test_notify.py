
"""Unit tests for Pala Alert notification services."""

from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest

from Backend.src import notify


# --------------------------------------------------
# 1. Telegram text tests
# --------------------------------------------------

def test_send_telegram_text_success(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token")

    mock_response = MagicMock()
    mock_response.__enter__.return_value.read.return_value = (
        b'{"ok": true, "result": {}}'
    )

    with patch("Backend.src.notify.urlopen", return_value=mock_response) as mock_urlopen:
        result = notify.send_telegram_text("12345", "Hello farmer")

    assert result["ok"] is True

    request = mock_urlopen.call_args.args[0]
    assert request.full_url.endswith("/sendMessage")


def test_send_telegram_text_missing_token(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)

    with pytest.raises(RuntimeError):
        notify.send_telegram_text("12345", "Hello")


def test_send_telegram_text_empty_message():
    with pytest.raises(ValueError):
        notify.send_telegram_text("12345", "   ")


# --------------------------------------------------
# 2. Telegram audio tests
# --------------------------------------------------

def test_send_telegram_audio_success(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token")

    mock_response = MagicMock()
    mock_response.__enter__.return_value.read.return_value = (
        b'{"ok": true, "result": {}}'
    )

    with patch("Backend.src.notify.urlopen", return_value=mock_response) as mock_urlopen:
        result = notify.send_telegram_audio(
            "12345", "https://example.com/audio.mp3"
        )

    assert result["ok"] is True

    request = mock_urlopen.call_args.args[0]
    assert request.full_url.endswith("/sendAudio")


def test_send_telegram_audio_empty_url():
    with pytest.raises(ValueError):
        notify.send_telegram_audio("12345", " ")


# --------------------------------------------------
# 3. Polly Hindi speech tests
# --------------------------------------------------

def test_synthesize_hindi_kajal_success(monkeypatch):
    mock_polly = MagicMock()
    mock_polly.synthesize_speech.return_value = {
        "AudioStream": BytesIO(b"fake-mp3-data")
    }

    monkeypatch.setattr(notify, "AWS_REGION", "ap-south-1")

    with patch("Backend.src.notify.boto3.client", return_value=mock_polly):
        result = notify.synthesize_hindi("नमस्ते किसान")

    assert result == b"fake-mp3-data"

    mock_polly.synthesize_speech.assert_called_once()
    assert mock_polly.synthesize_speech.call_args.kwargs["VoiceId"] == "Kajal"


def test_synthesize_hindi_empty_text():
    with pytest.raises(ValueError):
        notify.synthesize_hindi(" ")


# --------------------------------------------------
# 4. S3 upload tests
# --------------------------------------------------

def test_upload_audio_success(monkeypatch):
    monkeypatch.setenv("AUDIO_BUCKET", "test-audio-bucket")

    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = (
        "https://example.com/presigned-audio"
    )

    with patch("Backend.src.notify.boto3.client", return_value=mock_s3):
        result = notify.upload_audio_and_get_url(b"fake-mp3-data")

    assert result == "https://example.com/presigned-audio"

    upload_args = mock_s3.put_object.call_args.kwargs

    assert upload_args["Bucket"] == "test-audio-bucket"
    assert upload_args["Key"].startswith("alerts/")
    assert upload_args["ContentType"] == "audio/mpeg"
    assert upload_args["Body"] == b"fake-mp3-data"

    mock_s3.generate_presigned_url.assert_called_once()


def test_upload_audio_missing_bucket(monkeypatch):
    monkeypatch.delenv("AUDIO_BUCKET", raising=False)

    with pytest.raises(RuntimeError):
        notify.upload_audio_and_get_url(b"fake-mp3-data")


def test_upload_audio_empty_bytes(monkeypatch):
    monkeypatch.setenv("AUDIO_BUCKET", "test-audio-bucket")

    with pytest.raises(ValueError):
        notify.upload_audio_and_get_url(b"")


# --------------------------------------------------
# 5. Amazon Translate tests
# --------------------------------------------------

def test_translate_text_success():
    mock_translate = MagicMock()
    mock_translate.translate_text.return_value = {
        "TranslatedText": "नमस्ते"
    }

    with patch("Backend.src.notify.boto3.client", return_value=mock_translate):
        result = notify.translate_text("Hello", "hi")

    assert result == "नमस्ते"

    mock_translate.translate_text.assert_called_once_with(
        Text="Hello",
        SourceLanguageCode="auto",
        TargetLanguageCode="hi",
    )


def test_translate_text_empty_input():
    with pytest.raises(ValueError):
        notify.translate_text(" ", "hi")


def test_translate_text_missing_target_language():
    with pytest.raises(ValueError):
        notify.translate_text("Hello", " ")


# --------------------------------------------------
# 6. Complete alert workflow tests
# --------------------------------------------------

def test_send_alert_with_audio_success():
    with (
        patch("Backend.src.notify.send_telegram_text") as mock_text,
        patch("Backend.src.notify.synthesize_hindi", return_value=b"fake-mp3"),
        patch(
            "Backend.src.notify.upload_audio_and_get_url",
            return_value="https://example.com/audio.mp3",
        ),
        patch("Backend.src.notify.send_telegram_audio") as mock_audio,
    ):
        result = notify.send_alert_with_audio(
            "12345",
            "Frost warning!",
            "पाले की चेतावनी!",
        )

    assert result == {
        "text_sent": True,
        "audio_sent": True,
    }

    mock_text.assert_called_once()
    mock_audio.assert_called_once()


def test_send_alert_audio_failure_keeps_text():
    with (
        patch("Backend.src.notify.send_telegram_text") as mock_text,
        patch(
            "Backend.src.notify.synthesize_hindi",
            side_effect=RuntimeError("Polly unavailable"),
        ),
    ):
        result = notify.send_alert_with_audio(
            "12345",
            "Frost warning!",
            "पाले की चेतावनी!",
        )

    assert result == {
        "text_sent": True,
        "audio_sent": False,
    }

    mock_text.assert_called_once()


def test_send_alert_text_failure_still_attempts_audio():
    with (
        patch(
            "Backend.src.notify.send_telegram_text",
            side_effect=RuntimeError("Telegram unavailable"),
        ),
        patch(
            "Backend.src.notify.synthesize_hindi",
            return_value=b"fake-mp3",
        ),
        patch(
            "Backend.src.notify.upload_audio_and_get_url",
            return_value="https://example.com/audio.mp3",
        ),
        patch("Backend.src.notify.send_telegram_audio") as mock_audio,
    ):
        result = notify.send_alert_with_audio(
            "12345",
            "Frost warning!",
            "पाले की चेतावनी!",
        )

    assert result == {
        "text_sent": False,
        "audio_sent": True,
    }

    mock_audio.assert_called_once()
