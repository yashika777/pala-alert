
import pytest

from Backend.src.message import build_alert


@pytest.fixture
def sample_farmer():
    return {"name": "Ramesh"}


@pytest.fixture
def sample_result():
    return {
        "min_temp": 1,
        "min_hour": "05:00",
        "protect": [
            {
                "field": {"name": "North wheat field"},
                "action": "Give it a light irrigation this evening.",
            },
            {
                "field": {"name": "tomato nursery"},
                "action": "Cover it before sunset.",
            },
        ],
        "skipped": [
            {
                "field": {"name": "mustard field"},
                "reason": "not enough labour tonight",
            }
        ],
    }


def test_english_sample(sample_farmer, sample_result):
    result = build_alert(sample_farmer, sample_result, "en")

    expected = (
        "Namaste Ramesh ji. Frost risk tonight. "
        "The temperature may fall to 1 degree around 5 AM. "
        "Protect first: North wheat field. "
        "Give it a light irrigation this evening. "
        "Next: tomato nursery. Cover it before sunset. "
        "Not enough labour tonight for: mustard field. "
        "I will check again at 9 PM."
    )

    assert result["text"] == expected
    assert result["speech_text"] == expected



def test_hindi_sample(sample_farmer, sample_result):
    farmer = {"name": "रमेश"}

    result_data = {
        "min_temp": 1,
        "min_hour": "05:00",
        "protect": [
            {
                "field": {"name": "उत्तर वाला गेहूं का खेत"},
                "action": "शाम को हल्की सिंचाई कर दीजिए।",
            },
            {
                "field": {"name": "टमाटर की नर्सरी"},
                "action": "सूरज डूबने से पहले ढक दीजिए।",
            },
        ],
        "skipped": [
            {
                "field": {"name": "सरसों का खेत"},
                "reason": "not enough labour tonight",
            }
        ],
    }

    result = build_alert(farmer, result_data, "hi")

    expected = (
        "नमस्ते रमेश जी। "
        "आज रात पाला पड़ने का खतरा है। "
        "सुबह करीब 5 बजे तापमान 1 डिग्री तक गिर सकता है। "
        "सबसे पहले उत्तर वाला गेहूं का खेत बचाइए: "
        "शाम को हल्की सिंचाई कर दीजिए। "
        "फिर टमाटर की नर्सरी: "
        "सूरज डूबने से पहले ढक दीजिए। "
        "सरसों का खेत के लिए आज रात मज़दूर कम हैं। "
        "रात 9 बजे फिर से जाँच की जाएगी।"
    )

    assert result["text"] == expected
    assert result["speech_text"] == expected



def test_speech_text_is_under_400_characters(sample_farmer, sample_result):
    for language in ("en", "hi"):
        result = build_alert(sample_farmer, sample_result, language)
        assert len(result["speech_text"]) < 400


def test_unsupported_language_raises_error(sample_farmer, sample_result):
    with pytest.raises(ValueError):
        build_alert(sample_farmer, sample_result, "fr")
