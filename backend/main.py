"""
SilentSOS — FastAPI server.
Serves the responder dashboard with real-time Firestore data.
Deploy this on Google Cloud Run.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
import firebase_admin
from firebase_admin import credentials, firestore
import os
import time
import random
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()

# ─── App setup ────────────────────────────────────────────────────────────────

app = FastAPI(title="SilentSOS API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend from /static
app.mount("/static", StaticFiles(directory="../frontend"), name="static")

# ─── Firebase init (singleton) ────────────────────────────────────────────────

def get_db():
    if not firebase_admin._apps:
        cred = credentials.Certificate(os.environ.get("FIREBASE_CRED_PATH", "serviceAccount.json"))
        firebase_admin.initialize_app(cred)
    return firestore.client()


# ─── Models ───────────────────────────────────────────────────────────────────

class AcknowledgeRequest(BaseModel):
    responder_id: str
    notes: Optional[str] = ""

class StatusUpdate(BaseModel):
    status: str   # "acknowledged" | "dispatched" | "resolved" | "false_alarm"
    responder_id: str
    notes: Optional[str] = ""

class SimulateRequest(BaseModel):
    tweet_text: Optional[str] = None


# ─── Simulate pool (mirrors simulate_stream.py) ───────────────────────────────

_SIMULATE_POOL = [
    {"text": "बाढ़ आ गई है! हम Dharavi में फंसे हैं, घर की दूसरी मंजिल पर हैं। कृपया मदद करो! 3 बच्चे हैं। #MumbaiFloods",
     "lang": "hi", "_geo": (19.0437, 72.8527), "_locations": ["Dharavi", "Mumbai"],
     "_urgency": "critical", "_type": "flood", "_conf": 0.97,
     "_summary": "Family of 5 trapped on 2nd floor in Dharavi due to severe flooding, requesting immediate rescue."},
    {"text": "Anna nagar la thaanga mudiyala flood water vandhuruchu innum ethavathu panna mudiyuma",
     "lang": "ta", "_geo": (13.0996, 80.2120), "_locations": ["Anna Nagar", "Chennai"],
     "_urgency": "high", "_type": "flood", "_conf": 0.82,
     "_summary": "Person in Anna Nagar, Chennai reporting floodwater entering home and requesting help."},
    {"text": "Hyderabad Mehdipatnam area mein fire lagi hai, log phanse hain, please fire brigade bhejo!",
     "lang": "hi", "_geo": (17.3950, 78.4318), "_locations": ["Mehdipatnam", "Hyderabad"],
     "_urgency": "critical", "_type": "fire", "_conf": 0.94,
     "_summary": "Fire reported in Mehdipatnam, Hyderabad with people trapped — fire brigade urgently needed."},
    {"text": "ಬೆಂಗಳೂರಿನ ಮಾರತಹಳ್ಳಿಯಲ್ಲಿ ಮನೆ ತುಂಬಾ ನೀರು ಬಂದಿದೆ, ಸಹಾಯ ಮಾಡಿ!",
     "lang": "kn", "_geo": (12.9591, 77.6971), "_locations": ["Marathahalli", "Bengaluru"],
     "_urgency": "medium", "_type": "flood", "_conf": 0.68,
     "_summary": "House flooded in Marathahalli, Bengaluru — resident requesting assistance."},
    {"text": "আমরা কোলকাতার মানিকতলায় আটকে গেছি, বন্যার জল ঢুকে গেছে, সাহায্য করুন!",
     "lang": "bn", "_geo": (22.5804, 88.3805), "_locations": ["Maniktala", "Kolkata"],
     "_urgency": "critical", "_type": "flood", "_conf": 0.91,
     "_summary": "Family trapped in Maniktala, Kolkata with floodwater inside their home, urgent rescue needed."},
    {"text": "साताऱ्यात इमारत कोसळली, आत लोक अडकलेत, मदत पाठवा! #Satara",
     "lang": "mr", "_geo": (17.6805, 74.0183), "_locations": ["Satara"],
     "_urgency": "high", "_type": "earthquake", "_conf": 0.76,
     "_summary": "Building collapsed in Satara, multiple people trapped inside, requesting immediate rescue."},
    {"text": "Flood in Guwahati Maligaon area, water level rising fast, need rescue boat #AssamFloods",
     "lang": "en", "_geo": (26.1760, 91.6680), "_locations": ["Maligaon", "Guwahati"],
     "_urgency": "high", "_type": "flood", "_conf": 0.88,
     "_summary": "Rapidly rising floodwater in Maligaon, Guwahati — rescue boat requested."},
    {"text": "Chennai Saidapet mein bhukamp ke jhatke aaye, buildings hilne lage, log bahar nikal rahe hain",
     "lang": "hi", "_geo": (13.0195, 80.2209), "_locations": ["Saidapet", "Chennai"],
     "_urgency": "high", "_type": "earthquake", "_conf": 0.79,
     "_summary": "Earthquake tremors felt in Saidapet, Chennai — buildings shaking, residents evacuating."},
]


# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/api/signals")
def get_signals(
    urgency: Optional[str] = None,
    status: Optional[str] = "unacknowledged",
    limit: int = 50,
):
    db = get_db()
    # Fetch all, filter in Python — avoids composite index requirement
    docs = db.collection("distress_signals").stream()
    signals = []
    for doc in docs:
        data = doc.to_dict()
        if status and data.get("status") != status:
            continue
        if urgency and data.get("urgency") != urgency:
            continue
        data["id"] = doc.id
        if data.get("timestamp"):
            data["timestamp"] = data["timestamp"].isoformat()
        if data.get("coordinates"):
            gp = data["coordinates"]
            data["coordinates"] = {"lat": gp.latitude, "lng": gp.longitude}
        signals.append(data)

    signals.sort(key=lambda s: s.get("timestamp", ""), reverse=True)
    return {"signals": signals[:limit], "count": len(signals[:limit])}


@app.get("/api/signals/heatmap")
def get_heatmap_data():
    """Returns lat/lng + urgency weight for Google Maps HeatmapLayer."""
    db = get_db()
    docs = db.collection("distress_signals").stream()
    active_statuses = {"unacknowledged", "acknowledged", "dispatched"}
    urgency_weights = {"critical": 1.0, "high": 0.7, "medium": 0.4, "low": 0.2}
    points = []
    for doc in docs:
        d = doc.to_dict()
        if d.get("status") not in active_statuses:
            continue
        if not (d.get("lat") and d.get("lng")):
            continue
        points.append({
            "lat":     d["lat"],
            "lng":     d["lng"],
            "weight":  urgency_weights.get(d.get("urgency", "low"), 0.2),
            "urgency": d.get("urgency"),
            "summary": d.get("summary_en", ""),
            "id":      doc.id,
        })

    return {"points": points}


@app.get("/api/signals/{signal_id}")
def get_signal(signal_id: str):
    """Get a single distress signal by tweet ID."""
    db = get_db()
    doc = db.collection("distress_signals").document(signal_id).get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Signal not found")
    data = doc.to_dict()
    data["id"] = doc.id
    if data.get("timestamp"):
        data["timestamp"] = data["timestamp"].isoformat()
    return data


@app.patch("/api/signals/{signal_id}/status")
def update_signal_status(signal_id: str, update: StatusUpdate):
    """Responder updates the status of a signal (acknowledge, dispatch, resolve)."""
    valid_statuses = {"acknowledged", "dispatched", "resolved", "false_alarm"}
    if update.status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Status must be one of {valid_statuses}")

    db = get_db()
    ref = db.collection("distress_signals").document(signal_id)
    if not ref.get().exists:
        raise HTTPException(status_code=404, detail="Signal not found")

    ref.update({
        "status":          update.status,
        "responder_id":    update.responder_id,
        "responder_notes": update.notes,
        "updated_at":      firestore.SERVER_TIMESTAMP,
    })
    return {"ok": True, "signal_id": signal_id, "new_status": update.status}


@app.get("/api/stats")
def get_stats():
    """Dashboard summary stats."""
    db = get_db()
    all_docs = [d.to_dict() for d in db.collection("distress_signals").stream()]
    return {
        "total":           len(all_docs),
        "critical":        sum(1 for d in all_docs if d.get("urgency") == "critical"),
        "unacknowledged":  sum(1 for d in all_docs if d.get("status") == "unacknowledged"),
        "resolved":        sum(1 for d in all_docs if d.get("status") == "resolved"),
    }


@app.post("/api/simulate")
def simulate_signal(body: SimulateRequest = SimulateRequest()):
    """
    Inject a simulated distress tweet into Firestore.
    If tweet_text is provided, uses a fixed mock result for that text.
    Otherwise picks a random entry from the built-in demo pool.
    """
    tweet = random.choice(_SIMULATE_POOL)

    original_text = body.tweet_text if body.tweet_text else tweet["text"]
    lat, lng = tweet["_geo"]

    doc_id = f"sim_{int(time.time() * 1000)}_{random.randint(100, 999)}"
    doc = {
        "tweet_id":        doc_id,
        "original_text":   original_text,
        "language":        tweet["lang"],
        "distress_type":   tweet["_type"],
        "urgency":         tweet["_urgency"],
        "confidence":      tweet["_conf"],
        "summary_en":      tweet["_summary"],
        "locations_raw":   tweet["_locations"],
        "lat":             lat,
        "lng":             lng,
        "coordinates":     firestore.GeoPoint(lat, lng),
        "status":          "unacknowledged",
        "responder_notes": "",
        "timestamp":       datetime.now(timezone.utc),
        "source":          "simulation",
    }

    db = get_db()
    db.collection("distress_signals").document(doc_id).set(doc)

    return {
        "ok":        True,
        "signal_id": doc_id,
        "urgency":   tweet["_urgency"],
        "summary":   tweet["_summary"],
        "lat":       lat,
        "lng":       lng,
    }


@app.get("/health")
def health():
    return {"status": "ok", "service": "SilentSOS API"}
