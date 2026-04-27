"""
Seed Firestore with realistic demo distress signals for the SilentSOS dashboard.
Run once: venv/bin/python seed_firestore.py
"""

import os
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

load_dotenv()

CRED_PATH = os.environ.get("FIREBASE_CRED_PATH", "serviceAccount.json")

DEMO_SIGNALS = [
    {
        "tweet_id": "demo_001",
        "original_text": "बाढ़ आ गई है! हम Dharavi में फंसे हैं, घर की दूसरी मंजिल पर हैं। कृपया मदद करो! 3 बच्चे हैं। #MumbaiFloods",
        "language": "hi", "distress_type": "flood", "urgency": "critical",
        "confidence": 0.97,
        "summary_en": "Family of 5 trapped on 2nd floor in Dharavi due to severe flooding, requesting immediate rescue.",
        "locations_raw": ["Dharavi", "Mumbai"],
        "lat": 19.0437, "lng": 72.8527,
        "coordinates": firestore.GeoPoint(19.0437, 72.8527),
        "status": "unacknowledged", "responder_notes": "",
    },
    {
        "tweet_id": "demo_002",
        "original_text": "Anna nagar la thaanga mudiyala flood water vandhuruchu innum ethavathu panna mudiyuma",
        "language": "ta", "distress_type": "flood", "urgency": "high",
        "confidence": 0.82,
        "summary_en": "Person in Anna Nagar, Chennai reporting floodwater entering home and requesting help.",
        "locations_raw": ["Anna Nagar", "Chennai"],
        "lat": 13.0996, "lng": 80.2120,
        "coordinates": firestore.GeoPoint(13.0996, 80.2120),
        "status": "unacknowledged", "responder_notes": "",
    },
    {
        "tweet_id": "demo_003",
        "original_text": "साताऱ्यात इमारत कोसळली, आत लोक अडकलेत, मदत पाठवा! #Satara",
        "language": "mr", "distress_type": "earthquake", "urgency": "high",
        "confidence": 0.76,
        "summary_en": "Building collapsed in Satara, multiple people trapped inside, requesting immediate rescue.",
        "locations_raw": ["Satara"],
        "lat": 17.6805, "lng": 74.0183,
        "coordinates": firestore.GeoPoint(17.6805, 74.0183),
        "status": "acknowledged", "responder_notes": "Team dispatched from Pune",
    },
    {
        "tweet_id": "demo_004",
        "original_text": "আমরা কোলকাতার মানিকতলায় আটকে গেছি, বন্যার জল ঢুকে গেছে, সাহায্য করুন!",
        "language": "bn", "distress_type": "flood", "urgency": "critical",
        "confidence": 0.91,
        "summary_en": "Family trapped in Maniktala, Kolkata with floodwater inside their home, urgent rescue needed.",
        "locations_raw": ["Maniktala", "Kolkata"],
        "lat": 22.5804, "lng": 88.3805,
        "coordinates": firestore.GeoPoint(22.5804, 88.3805),
        "status": "unacknowledged", "responder_notes": "",
    },
    {
        "tweet_id": "demo_005",
        "original_text": "ಬೆಂಗಳೂರಿನ ಮಾರತಹಳ್ಳಿಯಲ್ಲಿ ಮನೆ ತುಂಬಾ ನೀರು ಬಂದಿದೆ, ಸಹಾಯ ಮಾಡಿ!",
        "language": "kn", "distress_type": "flood", "urgency": "medium",
        "confidence": 0.68,
        "summary_en": "House flooded in Marathahalli, Bengaluru — resident requesting assistance.",
        "locations_raw": ["Marathahalli", "Bengaluru"],
        "lat": 12.9591, "lng": 77.6971,
        "coordinates": firestore.GeoPoint(12.9591, 77.6971),
        "status": "dispatched", "responder_notes": "BBMP team en route",
    },
    {
        "tweet_id": "demo_006",
        "original_text": "Hyderabad Mehdipatnam area mein fire lagi hai, log phanse hain, please fire brigade bhejo!",
        "language": "hi", "distress_type": "fire", "urgency": "critical",
        "confidence": 0.94,
        "summary_en": "Fire reported in Mehdipatnam, Hyderabad with people trapped — fire brigade urgently needed.",
        "locations_raw": ["Mehdipatnam", "Hyderabad"],
        "lat": 17.3950, "lng": 78.4318,
        "coordinates": firestore.GeoPoint(17.3950, 78.4318),
        "status": "unacknowledged", "responder_notes": "",
    },
    {
        "tweet_id": "demo_007",
        "original_text": "Flood in Guwahati Maligaon area, water level rising fast, need rescue boat #AssamFloods",
        "language": "en", "distress_type": "flood", "urgency": "high",
        "confidence": 0.88,
        "summary_en": "Rapidly rising floodwater in Maligaon, Guwahati — rescue boat requested.",
        "locations_raw": ["Maligaon", "Guwahati"],
        "lat": 26.1760, "lng": 91.6680,
        "coordinates": firestore.GeoPoint(26.1760, 91.6680),
        "status": "resolved", "responder_notes": "Rescued by NDRF on Apr 26",
    },
]

def seed():
    cred = credentials.Certificate(CRED_PATH)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    col = db.collection("distress_signals")

    base_time = datetime.now(timezone.utc)

    for i, signal in enumerate(DEMO_SIGNALS):
        doc_id = signal.pop("tweet_id")
        signal["tweet_id"] = doc_id
        signal["timestamp"] = base_time - timedelta(minutes=i * 8)

        col.document(doc_id).set(signal)
        print(f"  [{signal['urgency'].upper():8s}] {signal['summary_en'][:60]}…")

    print(f"\nSeeded {len(DEMO_SIGNALS)} demo signals into Firestore collection 'distress_signals'.")

if __name__ == "__main__":
    print("Seeding Firestore demo data…\n")
    seed()
