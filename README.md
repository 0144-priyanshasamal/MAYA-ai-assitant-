# Maya — Personal AI Assistant

A hands-free, local-first **Personal AI Assistant** with a Stark-style cyan HUD, built with **FastAPI**, **plain HTML/CSS/JS**, **SQLite**, and an **OpenAI-compatible multimodal LLM**.

## Key Features
- **Hands-Free Voice & Global Listener**: Double-clap wake, continuous conversation with voice barge-in interruption, female TTS voice selection, and a system-wide Windows listener (`voice_daemon.py`) that responds to **"Maya ..."** across any app or tab.
- **Multimodal Vision**: Scan physical objects via webcam or capture your screen (`"Maya, what's on my screen?"`) for instant visual identification.
- **Email Assistant**: Read-only IMAP inbox reader (`GET /emails`) and AI email drafting (`POST /emails/draft`) without auto-sending.
- **Live Real-Time Info**: Live weather, IP-based location, and Google News RSS headlines (`live_info.py`) with zero extra API keys.
- **App & Web Control**: Whitelisted app/site launcher, active-tab closing, and direct search on YouTube, LinkedIn (including Jobs), Google, GitHub, Spotify, and Netflix (`launcher.py`).
- **Long-Term Memory & Documents**: Persistent SQLite memory with secret filtering, plus `.pdf`/`.txt` ingestion with semantic embedding search (`cosine_similarity`) and page citations.
- **Planning & Calendar Sync**: Proposes dated tasks with human-in-the-loop approval before saving, `.ics` export, and optional Google Calendar sync.

## Architecture

```mermaid
flowchart LR
    UI["HUD (HTML/CSS/JS + Web Speech + WebRTC)"] -->|HTTP JSON / FormData| API["app.py (FastAPI)"]
    DAEMON["voice_daemon.py (Global Mic + Screen Grab)"] -->|HTTP| API
    API --> LLM["llm.py (Chat, Vision, Embeddings)"]
    API --> MEM["memory.py (Fact Extraction + Secret Filter)"]
    API --> KNOW["knowledge.py (Chunking + Embedding/Keyword RAG)"]
    API --> PLAN["planner.py (Date & Approval Gate)"]
    API --> ACT["actions.py (.ics + Google Calendar)"]
    API --> MAIL["email_reader.py (Read-Only IMAP)"]
    API --> LIVE["live_info.py (Weather, Location, RSS News)"]
    API --> LAUNCH["launcher.py (Whitelisted Apps & Site Search)"]
    MEM --> DB["db.py (SQLite)"]
    KNOW --> DB
    PLAN --> DB
    ACT --> DB
```

## Local Setup & Run

1. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your credentials:
   ```powershell
   Copy-Item .env.example .env
   ```
4. Run the test suite:
   ```powershell
   pytest -v
   ```
5. Start Maya:
   ```powershell
   uvicorn app:app --reload
   ```
   Or double-click **`start_dorota.bat`** (or run `install_startup.ps1`) to launch Maya as a standalone desktop app window.

## Cloud Deployment (Web HUD)
For Linux cloud hosts (e.g., Render or Railway), use [requirements-web.txt](requirements-web.txt) and [Procfile](Procfile):
- **Build Command:** `pip install -r requirements-web.txt`
- **Start Command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`
- **Environment Variables:** set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (and optional `IMAP_*` / `GOOGLE_CALENDAR_ACCESS_TOKEN`).

*(Note: Local desktop app launching and the Windows background microphone daemon require running locally on Windows.)*

## Architecture Decisions
All technical trade-offs and design choices are documented in [decisions.md](decisions.md).
