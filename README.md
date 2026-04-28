# SilentSOS — Passive AI Disaster Victim Detection

During India's floods, earthquakes, and fires, thousands of victims post distress signals in Hindi, Tamil, Marathi, Bengali, Kannada, and other regional languages — but no one is systematically listening.

SilentSOS monitors social media in real time, classifies multilingual distress posts using Gemini 2.0 Flash, extracts locations, and plots them on a live responder map. Victims do nothing different — one tweet is enough.

Built for the **Vision Hack2Skill Google Hackathon** (April 2026).

---

## How it works

```
Twitter Stream (tweepy)
        │
        ▼
  Ingestion Pipeline
  (ingestion.py)
        │
        ▼
  Gemini 2.0 Flash           ← multilingual zero-shot classifier
  (classifier.py)              Hindi, Tamil, Marathi, Bengali,
    • is_distress?              Kannada, Malayalam, Gujarati,
    • urgency level             Punjabi, Odia, Urdu, English
    • location extraction       + Hinglish code-switching
        │
        ▼
  Nominatim Geocoder         ← free, no API key (OpenStreetMap)
        │
        ▼
  Firebase Firestore         ← real-time NoSQL database
        │
        ├──► Heatmap Layer   ← Leaflet.js + OpenStreetMap
        └──► Signal List     ← live responder dashboard
```

---

## Tech stack

| Layer | Technology |
|---|---|
| AI classifier | Gemini 2.0 Flash (`google-genai` ≥ 1.0) |
| Database | Firebase Firestore |
| Backend API | FastAPI + Uvicorn (Python 3.14) |
| Geocoding | Nominatim / OpenStreetMap (no API key) |
| Frontend map | Leaflet.js + OpenStreetMap tiles |
| Social ingest | Tweepy (Twitter/X filtered stream) |

---

## Project structure

```
silentsos/
├── backend/
│   ├── classifier.py        # Gemini 2.0 Flash classifier + MockClassifier fallback
│   ├── ingestion.py         # Twitter stream → classify → geocode → Firestore
│   ├── main.py              # FastAPI server (port 8000)
│   ├── seed_firestore.py    # Seeds demo signals into Firestore
│   ├── simulate_stream.py   # Streams simulated tweets for offline demos
│   ├── requirements.txt
│   ├── serviceAccount.json  # ← not committed — add your own
│   └── .env                 # ← not committed — add your own
└── frontend/
    └── dashboard.html       # Leaflet heatmap + live signal list
```

---

## Setup

### Prerequisites

| Credential | Source | Cost |
|---|---|---|
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com) → API keys | Free tier |
| `TWITTER_BEARER_TOKEN` | developer.twitter.com → App → Keys | Free tier |
| `serviceAccount.json` | Firebase console → Project settings → Service accounts | Free |

### 1. Clone and install

```bash
git clone https://github.com/Rish-200206/silentsos.git
cd silentsos/backend

python3 -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Add credentials

Place your Firebase service account key at `backend/serviceAccount.json`, then create `backend/.env`:

```
GEMINI_API_KEY=your_gemini_key_here
TWITTER_BEARER_TOKEN=your_twitter_token_here
FIREBASE_CRED_PATH=serviceAccount.json
```

### 3. Seed demo data

```bash
cd backend
FIREBASE_CRED_PATH=serviceAccount.json venv/bin/python seed_firestore.py
```

### 4. Start the server

```bash
cd backend
FIREBASE_CRED_PATH=serviceAccount.json venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000/static/dashboard.html**

---

## Running without API keys

A `MockClassifier` is built in for local development and demos. It runs offline and returns realistic classifications without calling Gemini.

```bash
# Test the classifier:
cd backend
venv/bin/python classifier.py --mock

# Stream simulated multilingual distress tweets to Firestore:
FIREBASE_CRED_PATH=serviceAccount.json venv/bin/python simulate_stream.py
```

---

## API reference

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `GET` | `/api/stats` | Dashboard summary counts |
| `GET` | `/api/signals` | List signals (filter by urgency / status) |
| `GET` | `/api/signals/heatmap` | Lat/lng + weight array for heatmap layer |
| `GET` | `/api/signals/{id}` | Single signal detail |
| `PATCH` | `/api/signals/{id}/status` | Update status (acknowledge / dispatch / resolve) |
| `POST` | `/api/simulate` | Inject a simulated distress signal |

---

## Dashboard

- Live heatmap with urgency-weighted heat layer
- Colour-coded markers — red (critical), orange (high), blue (medium)
- Signal list filterable by urgency and status
- Detail panel showing original multilingual tweet alongside English AI summary
- One-click responder workflow: Dispatch / Resolve / Mark as false alarm
- Simulate Alert button for live demos — injects a signal and flies the map to it
- 30-second auto-refresh
