"""
SilentSOS — Gemini-powered distress classifier + location extractor.
Uses the NEW google.genai SDK (google.generativeai is deprecated).
"""

import json
import re
import os
import time
from google import genai
from google.genai import types
from google.genai import errors as genai_errors
from dataclasses import dataclass
from typing import Optional

# ─── Config ───────────────────────────────────────────────────────────────────

GEMINI_MODEL = "gemini-2.0-flash"

# ─── Data model ───────────────────────────────────────────────────────────────

@dataclass
class ClassificationResult:
    is_distress: bool            # True = genuine cry for help
    confidence: float            # 0.0 – 1.0
    urgency: str                 # "critical" | "high" | "medium" | "low"
    language_detected: str       # "hi", "mr", "ta", "en", etc.
    distress_type: str           # "flood" | "fire" | "earthquake" | "trapped" | "medical" | "other"
    locations_raw: list[str]     # exact strings from tweet: ["Kurla", "Mumbai"]
    coordinates: Optional[tuple] # (lat, lng) after geocoding — filled later
    summary_en: str              # English summary for responder dashboard
    original_text: str           # the raw tweet


# ─── Master Gemini prompt ─────────────────────────────────────────────────────

SYSTEM_PROMPT = """
You are SilentSOS, an emergency triage AI embedded in India's disaster response network.

Your job: analyse a social media post and determine if it is a GENUINE distress signal
from someone who needs emergency help — NOT:
  - a journalist reporting on a disaster
  - someone expressing sympathy ("prayers for flood victims")
  - someone sharing old news or statistics
  - someone using crisis language metaphorically ("I'm dying of laughter")

India-specific context you must know:
  - Posts will be in Hindi (Devanagari), Marathi, Tamil, Telugu, Bengali, Kannada, Malayalam,
    Gujarati, Punjabi, Odia, Urdu, and/or English. Often code-switched (e.g. Hinglish).
  - Common distress words: बाढ़ bachao मदद help फंसा trapped मदद करो rescue sos
    पानी water आग fire भूकंप earthquake अस्पताल hospital जिंदगी life बचाओ save us
    (and equivalents across all Indian languages)
  - Location references are often local: colony names, landmark + district combos,
    pin codes, or neighbourhood names (e.g. "Dharavi", "Saidapet", "JP Nagar")

Return ONLY valid JSON — no markdown, no explanation, no extra text.

JSON schema:
{
  "is_distress": boolean,
  "confidence": float between 0 and 1,
  "urgency": "critical" | "high" | "medium" | "low",
  "language_detected": ISO 639-1 code string,
  "distress_type": "flood" | "fire" | "earthquake" | "trapped" | "medical" | "other",
  "locations_raw": [list of location strings extracted verbatim from the post],
  "summary_en": "1-sentence English summary for a responder dashboard"
}

Urgency guide:
  critical = life-threatening right now, confirmed trapped/injured
  high     = strong distress signal, may be in danger, urgent need
  medium   = possible distress, context unclear, worth flagging
  low      = very uncertain, monitor only

If is_distress is false, still return valid JSON but set confidence < 0.3
and urgency = "low" and locations_raw = [].
"""

def build_user_prompt(tweet_text: str, tweet_metadata: dict) -> str:
    """Build the per-tweet prompt, injecting metadata for richer context."""
    meta_str = ""
    if tweet_metadata.get("location"):
        meta_str += f"\nAccount location field: {tweet_metadata['location']}"
    if tweet_metadata.get("lang"):
        meta_str += f"\nTwitter-detected language: {tweet_metadata['lang']}"

    return f"""Analyse this social media post for disaster distress signals.
{meta_str}

POST TEXT:
{tweet_text}
"""


# ─── Classifier class ─────────────────────────────────────────────────────────

class GeminiClassifier:
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)

    def classify(self, tweet_text: str, tweet_metadata: dict = {}, _retries: int = 3) -> ClassificationResult:
        prompt = build_user_prompt(tweet_text, tweet_metadata)

        for attempt in range(_retries):
            try:
                response = self.client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.1,
                        response_mime_type="application/json",
                    ),
                )

                raw = response.text.strip()
                raw = re.sub(r"^```json\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw)

                data = json.loads(raw)

                return ClassificationResult(
                    is_distress       = bool(data.get("is_distress", False)),
                    confidence        = float(data.get("confidence", 0.0)),
                    urgency           = data.get("urgency", "low"),
                    language_detected = data.get("language_detected", "unknown"),
                    distress_type     = data.get("distress_type", "other"),
                    locations_raw     = data.get("locations_raw", []),
                    coordinates       = None,
                    summary_en        = data.get("summary_en", tweet_text[:120]),
                    original_text     = tweet_text,
                )

            except genai_errors.ClientError as e:
                if e.code == 429 and attempt < _retries - 1:
                    msg = str(e)
                    # Daily quota exhausted — retrying won't help
                    if "FreeTier" in msg and "limit: 0" in msg:
                        print(f"[QUOTA EXHAUSTED] Daily free-tier limit hit. Get a new API key from aistudio.google.com")
                        break
                    wait = 15 * (attempt + 1)
                    print(f"[RATE LIMIT] Waiting {wait}s (attempt {attempt + 1}/{_retries})")
                    time.sleep(wait)
                    continue
                print(f"[API ERROR] {e.code}: {str(e)[:200]}")
                break

            except (json.JSONDecodeError, KeyError, ValueError) as e:
                print(f"[CLASSIFIER ERROR] {e} | tweet: {tweet_text[:60]}")
                break

        return ClassificationResult(
            is_distress=False, confidence=0.0, urgency="low",
            language_detected="unknown", distress_type="other",
            locations_raw=[], coordinates=None,
            summary_en="[error]", original_text=tweet_text,
        )

    def classify_batch(self, tweets: list, delay_seconds: float = 1.0) -> list:
        results = []
        for i, tweet in enumerate(tweets):
            if i > 0:
                time.sleep(delay_seconds)
            result = self.classify(tweet["text"], tweet)
            results.append(result)
        return results


# ─── Mock classifier (no API key needed — for demo/testing) ───────────────────

class MockClassifier:
    """Drop-in replacement for GeminiClassifier when no API key is available."""

    _MOCK_RESPONSES = [
        ClassificationResult(
            is_distress=True, confidence=0.97, urgency="critical",
            language_detected="hi", distress_type="flood",
            locations_raw=["Dharavi", "Mumbai"],
            coordinates=None,
            summary_en="Family of 5 trapped on 2nd floor in Dharavi due to severe flooding, requesting immediate rescue.",
            original_text="",
        ),
        ClassificationResult(
            is_distress=False, confidence=0.12, urgency="low",
            language_detected="en", distress_type="other",
            locations_raw=[],
            coordinates=None,
            summary_en="Sympathetic post about Assam floods — not a personal distress signal.",
            original_text="",
        ),
        ClassificationResult(
            is_distress=True, confidence=0.82, urgency="high",
            language_detected="ta", distress_type="flood",
            locations_raw=["Anna Nagar", "Chennai"],
            coordinates=None,
            summary_en="Person in Anna Nagar, Chennai reporting flood water intrusion and requesting help.",
            original_text="",
        ),
        ClassificationResult(
            is_distress=False, confidence=0.05, urgency="low",
            language_detected="en", distress_type="other",
            locations_raw=[],
            coordinates=None,
            summary_en="Metaphorical use of 'flooded' — cricket match context, not a distress signal.",
            original_text="",
        ),
    ]

    def __init__(self):
        self._counter = 0

    def classify(self, tweet_text: str, tweet_metadata: dict = {}) -> ClassificationResult:
        result = self._MOCK_RESPONSES[self._counter % len(self._MOCK_RESPONSES)]
        self._counter += 1
        result.original_text = tweet_text
        return result

    def classify_batch(self, tweets: list, delay_seconds: float = 0) -> list:
        return [self.classify(t["text"], t) for t in tweets]


# ─── Quick test ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    api_key = os.environ.get("GEMINI_API_KEY")
    use_mock = "--mock" in sys.argv or not api_key

    if use_mock:
        print("=== SilentSOS Classifier Test (MOCK MODE — no API key used) ===\n")
        clf = MockClassifier()
    else:
        print("=== SilentSOS Classifier Test (LIVE — Gemini API) ===\n")
        clf = GeminiClassifier(api_key=api_key)

    test_tweets = [
        {
            "text": "बाढ़ आ गई है! हम Dharavi में फंसे हैं, घर की दूसरी मंजिल पर हैं। "
                    "कृपया मदद करो! 3 बच्चे हैं। #MumbaiFloods",
            "location": "Mumbai, India",
            "lang": "hi"
        },
        {
            "text": "Prayers for everyone affected by the Assam floods. "
                    "Please donate to relief funds. #AssamFloods",
            "lang": "en"
        },
        {
            "text": "Anna nagar la thaanga mudiyala flood water vandhuruchu "
                    "innum ethavathu panna mudiyuma",
            "location": "Chennai",
            "lang": "ta"
        },
        {
            "text": "The cricket match was flooded with excitement today!",
            "lang": "en"
        },
    ]

    for tweet in test_tweets:
        result = clf.classify(tweet["text"], tweet)
        status = "DISTRESS" if result.is_distress else "SAFE   "
        print(f"[{status}] conf={result.confidence:.2f} | urgency={result.urgency} | lang={result.language_detected}")
        print(f"  locs={result.locations_raw}")
        print(f"  → {result.summary_en}\n")
