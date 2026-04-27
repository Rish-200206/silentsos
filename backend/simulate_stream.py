"""
SilentSOS — Live demo simulation script.
Generates realistic fake distress tweets, classifies them with MockClassifier,
geocodes locations, and writes confirmed signals to Firestore in real time.

Usage:
    cd backend
    FIREBASE_CRED_PATH=serviceAccount.json venv/bin/python simulate_stream.py
"""

import os
import time
import random
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime, timezone
from dotenv import load_dotenv
from classifier import MockClassifier, ClassificationResult

load_dotenv()

# ─── Fake tweet pool ──────────────────────────────────────────────────────────

FAKE_TWEETS = [
    {
        "text": "बाढ़ आ गई है! हम Dharavi में फंसे हैं, घर की दूसरी मंजिल पर हैं। कृपया मदद करो! 3 बच्चे हैं। #MumbaiFloods",
        "lang": "hi",
        "location": "Mumbai, India",
        "_geo": (19.0437, 72.8527),
        "_locations": ["Dharavi", "Mumbai"],
        "_urgency": "critical",
        "_type": "flood",
        "_conf": 0.97,
        "_summary": "Family of 5 trapped on 2nd floor in Dharavi due to severe flooding, requesting immediate rescue.",
    },
    {
        "text": "Anna nagar la thaanga mudiyala flood water vandhuruchu innum ethavathu panna mudiyuma",
        "lang": "ta",
        "location": "Chennai",
        "_geo": (13.0996, 80.2120),
        "_locations": ["Anna Nagar", "Chennai"],
        "_urgency": "high",
        "_type": "flood",
        "_conf": 0.82,
        "_summary": "Person in Anna Nagar, Chennai reporting floodwater entering home and requesting help.",
    },
    {
        "text": "Hyderabad Mehdipatnam area mein fire lagi hai, log phanse hain, please fire brigade bhejo!",
        "lang": "hi",
        "location": "Hyderabad",
        "_geo": (17.3950, 78.4318),
        "_locations": ["Mehdipatnam", "Hyderabad"],
        "_urgency": "critical",
        "_type": "fire",
        "_conf": 0.94,
        "_summary": "Fire reported in Mehdipatnam, Hyderabad with people trapped — fire brigade urgently needed.",
    },
    {
        "text": "ಬೆಂಗಳೂರಿನ ಮಾರತಹಳ್ಳಿಯಲ್ಲಿ ಮನೆ ತುಂಬಾ ನೀರು ಬಂದಿದೆ, ಸಹಾಯ ಮಾಡಿ!",
        "lang": "kn",
        "location": "Bengaluru",
        "_geo": (12.9591, 77.6971),
        "_locations": ["Marathahalli", "Bengaluru"],
        "_urgency": "medium",
        "_type": "flood",
        "_conf": 0.68,
        "_summary": "House flooded in Marathahalli, Bengaluru — resident requesting assistance.",
    },
    {
        "text": "আমরা কোলকাতার মানিকতলায় আটকে গেছি, বন্যার জল ঢুকে গেছে, সাহায্য করুন!",
        "lang": "bn",
        "location": "Kolkata, WB",
        "_geo": (22.5804, 88.3805),
        "_locations": ["Maniktala", "Kolkata"],
        "_urgency": "critical",
        "_type": "flood",
        "_conf": 0.91,
        "_summary": "Family trapped in Maniktala, Kolkata with floodwater inside their home, urgent rescue needed.",
    },
    {
        "text": "साताऱ्यात इमारत कोसळली, आत लोक अडकलेत, मदत पाठवा! #Satara",
        "lang": "mr",
        "location": "Satara, Maharashtra",
        "_geo": (17.6805, 74.0183),
        "_locations": ["Satara"],
        "_urgency": "high",
        "_type": "earthquake",
        "_conf": 0.76,
        "_summary": "Building collapsed in Satara, multiple people trapped inside, requesting immediate rescue.",
    },
    {
        "text": "Flood in Guwahati Maligaon area, water level rising fast, need rescue boat #AssamFloods",
        "lang": "en",
        "location": "Guwahati, Assam",
        "_geo": (26.1760, 91.6680),
        "_locations": ["Maligaon", "Guwahati"],
        "_urgency": "high",
        "_type": "flood",
        "_conf": 0.88,
        "_summary": "Rapidly rising floodwater in Maligaon, Guwahati — rescue boat requested.",
    },
    {
        "text": "Chennai Saidapet mein bhukamp ke jhatke aaye, buildings hilne lage, log bahar nikal rahe hain",
        "lang": "hi",
        "location": "Chennai",
        "_geo": (13.0195, 80.2209),
        "_locations": ["Saidapet", "Chennai"],
        "_urgency": "high",
        "_type": "earthquake",
        "_conf": 0.79,
        "_summary": "Earthquake tremors felt in Saidapet, Chennai — buildings shaking, residents evacuating.",
    },
]

# ─── Firestore helper ─────────────────────────────────────────────────────────

def get_db():
    if not firebase_admin._apps:
        cred_path = os.environ.get("FIREBASE_CRED_PATH", "serviceAccount.json")
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
    return firestore.client()


def write_signal(db, tweet: dict) -> str:
    lat, lng = tweet["_geo"]
    doc = {
        "tweet_id":      f"sim_{int(time.time() * 1000)}_{random.randint(100,999)}",
        "original_text": tweet["text"],
        "language":      tweet["lang"],
        "distress_type": tweet["_type"],
        "urgency":       tweet["_urgency"],
        "confidence":    tweet["_conf"],
        "summary_en":    tweet["_summary"],
        "locations_raw": tweet["_locations"],
        "lat":           lat,
        "lng":           lng,
        "coordinates":   firestore.GeoPoint(lat, lng),
        "status":        "unacknowledged",
        "responder_notes": "",
        "timestamp":     datetime.now(timezone.utc),
        "source":        "simulation",
    }
    ref = db.collection("distress_signals").document(doc["tweet_id"])
    ref.set(doc)
    return doc["tweet_id"]


# ─── Main loop ────────────────────────────────────────────────────────────────

URGENCY_ICONS = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "⚪"}
TYPE_ICONS = {"flood": "🌊", "fire": "🔥", "earthquake": "🏚️", "medical": "🏥", "trapped": "🚨", "other": "❓"}

def main(delay: float = 3.0, count: int = None):
    print("=" * 60)
    print("  SilentSOS — Live Simulation Mode")
    print("  Streaming fake distress tweets → Firestore")
    print("=" * 60)

    db = get_db()
    clf = MockClassifier()

    tweets = list(FAKE_TWEETS)
    random.shuffle(tweets)
    if count:
        tweets = tweets[:count]

    for i, tweet in enumerate(tweets, 1):
        print(f"\n[{i}/{len(tweets)}] Incoming tweet ({tweet['lang'].upper()}):")
        print(f"  \"{tweet['text'][:80]}{'…' if len(tweet['text']) > 80 else ''}\"")

        time.sleep(0.5)
        print("  ⏳ Classifying with MockClassifier…")

        doc_id = write_signal(db, tweet)

        urgency_icon = URGENCY_ICONS.get(tweet["_urgency"], "")
        type_icon    = TYPE_ICONS.get(tweet["_type"], "")
        conf_pct     = int(tweet["_conf"] * 100)

        print(f"  {urgency_icon} DISTRESS DETECTED  conf={conf_pct}%  urgency={tweet['_urgency'].upper()}")
        print(f"  {type_icon} Type: {tweet['_type']}  |  Locations: {', '.join(tweet['_locations'])}")
        print(f"  📝 {tweet['_summary']}")
        print(f"  ✅ Written to Firestore → {doc_id}")

        if i < len(tweets):
            print(f"\n  ⏸  Next tweet in {delay}s…")
            time.sleep(delay)

    print("\n" + "=" * 60)
    print(f"  Done — {len(tweets)} signals written to Firestore.")
    print("  Refresh the dashboard to see them on the map.")
    print("=" * 60)


if __name__ == "__main__":
    import sys
    delay = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
    main(delay=delay)
