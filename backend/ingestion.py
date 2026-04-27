"""
SilentSOS — Ingestion pipeline.
Streams tweets → classifies → geocodes → writes to Firestore.
Run this as a long-running background process (systemd, Cloud Run job, etc.)
"""

import os
import time
import tweepy
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime, timezone
import urllib.request
import urllib.parse
import json as _json

from classifier import GeminiClassifier, ClassificationResult

# ─── Config (set via environment variables — never hardcode secrets) ───────────

GEMINI_API_KEY       = os.environ["GEMINI_API_KEY"]
TWITTER_BEARER_TOKEN = os.environ["TWITTER_BEARER_TOKEN"]
GOOGLE_MAPS_API_KEY  = os.environ.get("GOOGLE_MAPS_API_KEY", "")  # optional — Nominatim used instead
FIREBASE_CRED_PATH   = os.environ.get("FIREBASE_CRED_PATH", "serviceAccount.json")

# Only classify tweets above this confidence threshold
DISTRESS_CONFIDENCE_THRESHOLD = 0.55

# Search query — monitors India disaster keywords across major languages
# Extend this list as needed; Twitter limits query to ~1024 chars
STREAM_RULES = [
    # English
    "flood rescue help trapped SOS (India OR Mumbai OR Chennai OR Kolkata OR Delhi OR Bangalore) -is:retweet",
    "earthquake stuck help rescue India -is:retweet",
    "fire trapped help India -is:retweet",
    # Hindi
    "बाढ़ बचाओ मदद -is:retweet",
    "भूकंप फंसा मदद -is:retweet",
    "आग फंसे बचाओ -is:retweet",
    # Tamil
    "வெள்ளம் உதவி மீட்பு -is:retweet",
    # Marathi
    "पूर मदत वाचवा -is:retweet",
    # Bengali
    "বন্যা সাহায্য উদ্ধার -is:retweet",
]


# ─── Firebase init ────────────────────────────────────────────────────────────

def init_firebase() -> firestore.Client:
    cred = credentials.Certificate(FIREBASE_CRED_PATH)
    firebase_admin.initialize_app(cred)
    return firestore.client()


# ─── Geocoder ─────────────────────────────────────────────────────────────────

class Geocoder:
    """
    Free geocoder using Nominatim (OpenStreetMap) — no API key needed.
    Rate limit: max 1 request/second (we respect this with a 1s sleep).
    """
    NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

    def __init__(self, api_key: str = ""):
        # api_key kept for interface compatibility but not used
        self._cache = {}

    def geocode(self, location_strings: list[str]) -> tuple[float, float] | None:
        for loc in location_strings:
            if loc in self._cache:
                return self._cache[loc]
            try:
                params = urllib.parse.urlencode({
                    "q":              loc + ", India",
                    "countrycodes":   "in",
                    "format":         "json",
                    "limit":          1,
                })
                req = urllib.request.Request(
                    f"{self.NOMINATIM_URL}?{params}",
                    headers={"User-Agent": "SilentSOS-DisasterBot/1.0"},
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = _json.loads(resp.read())
                if data:
                    coords = (float(data[0]["lat"]), float(data[0]["lon"]))
                    self._cache[loc] = coords
                    time.sleep(1)   # Nominatim fair-use: 1 req/sec
                    return coords
            except Exception as e:
                print(f"[GEOCODE ERROR] {loc}: {e}")
        return None


# ─── Firestore writer ─────────────────────────────────────────────────────────

def write_to_firestore(db: firestore.Client, result: ClassificationResult, tweet_id: str):
    """
    Write a distress signal to Firestore.
    Collection: 'distress_signals'
    Each document is one confirmed distress tweet.
    """
    doc = {
        "tweet_id":         tweet_id,
        "timestamp":        datetime.now(timezone.utc),
        "original_text":    result.original_text,
        "language":         result.language_detected,
        "distress_type":    result.distress_type,
        "urgency":          result.urgency,
        "confidence":       result.confidence,
        "summary_en":       result.summary_en,
        "locations_raw":    result.locations_raw,
        "coordinates":      None,
        "lat":              None,
        "lng":              None,
        "status":           "unacknowledged",  # responder updates this
        "responder_notes":  "",
    }

    if result.coordinates:
        lat, lng = result.coordinates
        doc["lat"]         = lat
        doc["lng"]         = lng
        # GeoPoint for native Firestore geo queries
        doc["coordinates"] = firestore.GeoPoint(lat, lng)

    db.collection("distress_signals").document(tweet_id).set(doc)
    print(f"[FIRESTORE] Written: {tweet_id} | {result.urgency} | {result.summary_en[:60]}")


# ─── Twitter streaming listener ───────────────────────────────────────────────

class SilentSOSStream(tweepy.StreamingClient):
    def __init__(self, bearer_token: str, classifier: GeminiClassifier,
                 geocoder: Geocoder, db: firestore.Client):
        super().__init__(bearer_token)
        self.classifier = classifier
        self.geocoder   = geocoder
        self.db         = db
        self.processed  = 0
        self.flagged     = 0

    def on_tweet(self, tweet):
        self.processed += 1
        text = tweet.text

        # Skip very short tweets — too little signal for classification
        if len(text) < 20:
            return

        metadata = {}
        if hasattr(tweet, "lang"):
            metadata["lang"] = tweet.lang

        result = self.classifier.classify(text, metadata)

        if result.is_distress and result.confidence >= DISTRESS_CONFIDENCE_THRESHOLD:
            self.flagged += 1

            # Geocode the locations Gemini extracted
            if result.locations_raw:
                result.coordinates = self.geocoder.geocode(result.locations_raw)

            write_to_firestore(self.db, result, str(tweet.id))

            print(f"[ALERT {result.urgency.upper()}] {result.summary_en}")
            print(f"  Locs: {result.locations_raw} → coords: {result.coordinates}")
            print(f"  Processed: {self.processed} | Flagged: {self.flagged}\n")

    def on_errors(self, errors):
        print(f"[STREAM ERROR] {errors}")

    def on_disconnect(self):
        print("[STREAM] Disconnected — will reconnect in 30s")
        time.sleep(30)


# ─── Stream setup ─────────────────────────────────────────────────────────────

def setup_stream_rules(client: tweepy.StreamingClient):
    """Clear old rules and add fresh ones."""
    existing = client.get_rules()
    if existing.data:
        ids = [rule.id for rule in existing.data]
        client.delete_rules(ids)
        print(f"[STREAM] Deleted {len(ids)} old rules")

    for rule in STREAM_RULES:
        client.add_rules(tweepy.StreamRule(rule))
    print(f"[STREAM] Added {len(STREAM_RULES)} rules")


# ─── Entry point ──────────────────────────────────────────────────────────────

def main():
    print("=== SilentSOS starting ===")

    db        = init_firebase()
    clf       = GeminiClassifier(api_key=GEMINI_API_KEY)
    geocoder  = Geocoder(api_key=GOOGLE_MAPS_API_KEY)

    stream = SilentSOSStream(
        bearer_token=TWITTER_BEARER_TOKEN,
        classifier=clf,
        geocoder=geocoder,
        db=db,
    )

    setup_stream_rules(stream)

    print("[STREAM] Listening for distress signals…")
    stream.filter(
        tweet_fields=["text", "lang", "geo", "created_at", "author_id"],
        expansions=["geo.place_id"],
        place_fields=["full_name", "country_code", "geo"],
    )


if __name__ == "__main__":
    main()
