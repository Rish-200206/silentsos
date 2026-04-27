# SilentSOS — Passive AI Disaster Victim Detection

> "Every existing crisis app assumes the victim can use it.  
> SilentSOS works on existing behaviour — one desperate tweet in any Indian language  
> is enough. The AI does everything. No app, no registration, no special Wi-Fi required."

Built for the **Vision Hack2Skill Google Hackathon** (April 2026).

---

## Problem Statement

During India's floods, earthquakes, and fires, thousands of victims post distress signals on social media in Hindi, Tamil, Marathi, Bengali, Kannada, and other regional languages — but no one is systematically listening. First responders lack the tools to detect these signals at scale, in real time, across multiple languages.

SilentSOS is a **passive monitoring system**: victims do nothing different. They post one tweet. The AI detects it, classifies the urgency, extracts the location, and puts a pin on a responder's map within seconds.

---

## Architecture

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
  (project: silentsos-31eb7)
        │
        ├──► Heatmap Layer   ← Leaflet.js + OpenStreetMap
        └──► Signal List     ← live responder dashboard
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| AI Classifier | Gemini 2.0 Flash (`google-genai` SDK ≥ 1.0) |
| Database | Firebase Firestore |
| Backend API | FastAPI + Uvicorn (Python 3.14) |
| Geocoding | Nominatim / OpenStreetMap (free, no key) |
| Frontend map | Leaflet.js + OpenStreetMap tiles |
| Social ingest | Tweepy (Twitter/X stream) |
| Environment | python-dotenv |

---

## Project Structure

```
silentsos/
├── backend/
│   ├── classifier.py        # Gemini 2.0 Flash classifier + MockClassifier
│   ├── ingestion.py         # Twitter stream → classify → geocode → Firestore
│   ├── main.py              # FastAPI server (port 8000)
│   ├── seed_firestore.py    # Seeds 7 demo signals into Firestore
│   ├── simulate_stream.py   # Live demo — streams fake tweets to Firestore
│   ├── requirements.txt
│   ├── serviceAccount.json  # ← NOT committed (add yours manually)
│   └── .env                 # ← NOT committed (add yours manually)
└── frontend/
    └── dashboard.html       # Leaflet map + Firestore-backed signal list
```

---

## Setup

### Prerequisites

| Credential | Where to get it | Cost |
|---|---|---|
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com) → API keys | Free tier |
| `TWITTER_BEARER_TOKEN` | developer.twitter.com → App → Keys | Free tier |
| `serviceAccount.json` | Firebase console → Project settings → Service accounts → Generate key | Free |

### 1. Clone and install

```bash
git clone https://github.com/rishpatil/silentsos.git
cd silentsos/backend

python3 -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Add credentials

```bash
# Place your Firebase service account key:
cp /path/to/your-key.json backend/serviceAccount.json

# Create .env:
cat > backend/.env << EOF
GEMINI_API_KEY=your_gemini_key_here
TWITTER_BEARER_TOKEN=your_twitter_token_here
FIREBASE_CRED_PATH=serviceAccount.json
EOF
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

### 5. Open the dashboard

Navigate to: **http://localhost:8000/static/dashboard.html**

---

## Running Modes

### Mock mode (no API key needed — great for demos)

```bash
# Test classifier only:
cd backend
venv/bin/python classifier.py --mock

# Stream simulated tweets to Firestore (3-second delay between each):
FIREBASE_CRED_PATH=serviceAccount.json venv/bin/python simulate_stream.py
```

### Live mode (Gemini API key required)

```bash
cd backend
source venv/bin/activate
export $(cat .env | xargs)
python ingestion.py   # starts Twitter stream
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `GET` | `/api/stats` | Dashboard summary counts |
| `GET` | `/api/signals` | List signals (filter by urgency/status) |
| `GET` | `/api/signals/heatmap` | Lat/lng + weight for heatmap |
| `GET` | `/api/signals/{id}` | Single signal detail |
| `PATCH` | `/api/signals/{id}/status` | Acknowledge / dispatch / resolve |
| `POST` | `/api/simulate` | Inject a simulated distress signal (demo) |

---

## Dashboard Features

- **Live heatmap** — Leaflet.js heat layer, colour-coded by urgency
- **Coloured markers** — red (critical), orange (high), blue (medium), grey (low)
- **Signal list** — filterable by urgency or acknowledgement status
- **Detail panel** — original multilingual tweet + English AI summary + action buttons
- **Dispatch / Resolve / False alarm** — one-click responder workflow
- **Simulate Alert button** — injects a random demo signal live during presentations
- **30-second auto-refresh** — always current

---

## Demo Script (for judges)

1. Open `http://localhost:8000/static/dashboard.html`
2. Click **Simulate Alert** — watch a new pin appear on the map within 2 seconds
3. Click the new card in the sidebar — see the original multilingual tweet and AI summary
4. Click **Dispatch team** — status updates live
5. Show `classifier.py` — point to `SYSTEM_PROMPT` and the `gemini-2.0-flash` call
6. Explain: *"The victim just tweeted in Hindi/Tamil/Bengali. They didn't install anything. Gemini read it, knew it was distress, extracted the neighbourhood, and it's on the responder map."*
