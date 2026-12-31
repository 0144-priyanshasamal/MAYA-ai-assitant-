# Architectural Decisions

## D-1: Web framework — FastAPI
Date: 2026-12-26
Status: Accepted
Problem: Need a Python web backend to serve HTML/JS and JSON APIs for chat, uploads, tasks, and calendar export.
Options considered: FastAPI, Flask, Django.
Chosen: FastAPI.
Why: Built-in request validation with Pydantic, automatic interactive API docs (`/docs`), and clean route definitions.
Why the others were rejected: Flask requires extra extensions for validation and OpenAPI docs; Django brings an ORM, admin panel, and template machinery that add unnecessary setup for a small single-user app.
Cost of this choice / when to revisit: Coupled to ASGI (`uvicorn`) and Pydantic; revisit only if a full batteries-included admin/auth system is needed later.

## D-2: Frontend — Plain HTML and JS
Date: 2026-12-26
Status: Accepted
Problem: Need a lightweight local UI for chat, memory management, file uploads, and task approval.
Options considered: Plain HTML/CSS/JS, React (or similar SPA framework).
Chosen: Plain HTML, CSS, and vanilla JavaScript.
Why: Zero build step (`npm`/bundlers not required) and every DOM update and `fetch` call is transparent and easy to explain.
Why the others were rejected: React adds Node tooling, JSX compilation, and state-management overhead that distracts from core backend and AI concepts.
Cost of this choice / when to revisit: Manual DOM updates can get repetitive as UI grows; revisit if the UI expands into many complex interactive views.

## D-3: Database — SQLite
Date: 2026-12-26
Status: Accepted
Problem: Need persistent storage for chat history, memories, tasks, and document chunks.
Options considered: SQLite, PostgreSQL, JSON files on disk.
Chosen: SQLite.
Why: Built into Python (`sqlite3`), requires no separate database server, and handles single-user reads/writes reliably with SQL.
Why the others were rejected: PostgreSQL requires installing and running a separate service; plain JSON files risk corruption on concurrent writes and lack query filtering.
Cost of this choice / when to revisit: Single-writer lock limits concurrency; revisit if moving to multiple concurrent users or a hosted multi-instance deployment.

## D-4: Model provider — Hosted LLM via OpenAI-compatible API
Date: 2026-12-26
Status: Accepted
Problem: Need a capable language model for conversation, structured JSON extraction, and planning.
Options considered: Hosted OpenAI-compatible HTTP API, local open-weights model, fine-tuned model.
Chosen: Hosted LLM via OpenAI-compatible `/chat/completions` API.
Why: No local GPU required, fast responses, and switching providers only requires changing environment variables (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`).
Why the others were rejected: Local models need heavy RAM/VRAM or run slowly on CPU; fine-tuning is out of scope and unnecessary for prompt-driven study assistance.
Cost of this choice / when to revisit: Requires internet access, an API key, and per-token cost; revisit if strict offline privacy or zero-cost local inference is required.

## D-5: Document retrieval — Keyword search first
Date: 2026-12-26
Status: Replaced by D-16
Problem: Need to find relevant passages from uploaded PDF/TXT study materials to answer questions with page citations.
Options considered: Keyword overlap search, vector database with embeddings.
Chosen: Keyword overlap search (shared words, ignoring common stop words).
Why: Easy to understand, inspect, and debug; requires no embedding model or extra dependencies; provides a clear baseline to compare against embeddings later.
Why the others were rejected: Vector databases add setup complexity and hide why a chunk matched behind cosine similarity numbers.
Cost of this choice / when to revisit: Misses synonyms and paraphrased concepts; revisit in the optional post-Step-9 extension to compare recall/accuracy against embeddings.

## D-6: Voice input/output — Browser speech APIs
Date: 2026-12-26
Status: Accepted
Problem: Need optional voice input and spoken replies in the web app.
Options considered: Browser `SpeechRecognition` and `speechSynthesis`, external speech-to-text/text-to-speech APIs.
Chosen: Browser speech features.
Why: Zero backend code, zero extra API keys, and works directly in supported browsers.
Why the others were rejected: External speech APIs add cost, audio upload handling, and extra credentials.
Cost of this choice / when to revisit: Browser support varies (primarily Chromium-based browsers for `SpeechRecognition`) and recognition may send audio to a browser vendor's cloud service; revisit if cross-browser or offline speech is required.

## D-7: Calendar integration — `.ics` file export
Date: 2026-12-26
Status: Accepted
Problem: Need to export approved study tasks into the user's calendar.
Options considered: `.ics` (iCalendar) file download, Google Calendar API.
Chosen: `.ics` file export.
Why: No OAuth2 consent screen, client secrets, or token refresh logic needed; imports into Google Calendar, Outlook, and Apple Calendar.
Why the others were rejected: Google Calendar API adds significant auth setup for a local v1 prototype.
Cost of this choice / when to revisit: One-way manual import rather than live two-way sync; revisit in the optional extension after Step 9.

## D-8: Orchestration — No agent framework
Date: 2026-12-26
Status: Accepted
Problem: Need to coordinate chat, memory, document retrieval, and task planning.
Options considered: Direct Python functions and HTTP calls, agent frameworks (e.g., LangChain).
Chosen: Direct Python modules without an agent framework.
Why: Every prompt, API request, JSON parse, and database write is explicit, making the codebase easy to read, test, and defend in a viva.
Why the others were rejected: Frameworks hide prompt construction and control flow behind abstractions that break or change frequently.
Cost of this choice / when to revisit: More manual wiring if complex multi-step tool loops are added later; revisit only if orchestration grows beyond simple request/response flows.

## D-9: Serving the frontend — FastAPI StaticFiles + FileResponse
Date: 2026-12-26
Status: Accepted
Problem: Need FastAPI to serve `static/index.html` at `/` and CSS/JS assets under `/static`.
Options considered: `StaticFiles` + `FileResponse`, Jinja2 templates, inline HTML strings in `app.py`.
Chosen: `StaticFiles` mounted at `/static` and `FileResponse("static/index.html")` on `GET /`.
Why: Keeps HTML/CSS/JS cleanly separated from Python routes with zero template-engine setup.
Why the others were rejected: Jinja2 adds a dependency and server-side rendering logic we do not need; inline HTML strings make `app.py` messy and hard to edit.
Cost of this choice / when to revisit: Assumes the server is started from the project root where `static/` lives; revisit only if server-side HTML templating becomes necessary.

## D-10: LLM HTTP client — Direct requests.post instead of provider SDK
Date: 2026-12-28
Status: Accepted
Problem: Need to call an OpenAI-compatible `/chat/completions` endpoint with timeouts and clear error messages.
Options considered: `requests.post` directly, official `openai` Python SDK.
Chosen: `requests.post` with a 30-second timeout and explicit status/exception handling in `llm.py`.
Why: Every header, URL, payload, timeout, and error branch is visible in ~50 lines of standard Python, and works across any OpenAI-compatible provider.
Why the others were rejected: The `openai` SDK hides HTTP retries/errors behind extra abstractions and adds another dependency.
Cost of this choice / when to revisit: Streaming responses or tool-calling schemas would take more boilerplate; revisit if streaming tokens becomes a requirement.

## D-11: SQLite persistence — Parameterised queries and 10-message context cap
Date: 2026-12-30
Status: Accepted
Problem: Need chat history, memories, tasks, and document chunks to survive restarts without risking SQL injection or exceeding prompt token limits.
Options considered: Send full chat history vs. last 10 messages; raw SQL string formatting vs. `?` parameterised queries.
Chosen: Parameterised SQLite queries (`?` placeholders) in `db.py` and sending the last 10 saved messages as context to `ask()`.
Why: `?` placeholders prevent SQL injection by separating SQL structure from user data; capping at 10 messages keeps latency and token costs predictable.
Why the others were rejected: String interpolation (`f"..."`) in SQL is a security vulnerability; sending unbounded history slows down requests and can hit model context limits.
Cost of this choice / when to revisit: Older turns beyond 10 messages are not sent directly (mitigated in Step 5 by extracting lasting facts into `memories`); revisit if longer-horizon conversation summaries are needed.

## D-12: Memory extraction — JSON envelope with raw fallback and secret filter
Date: 2026-12-30
Status: Accepted
Problem: Need the model to return a conversational reply plus structured facts (`memories`) and task proposals (`tasks`) in one call, without crashing on malformed output or storing secrets.
Options considered: Single JSON-formatted response with validation vs. two separate LLM calls (one for reply, one for extraction).
Chosen: Single JSON response validated by `parse_model_json()`, with a raw-text fallback and regex-based secret filtering in `memory.py`.
Why: Cuts latency and API usage in half compared to two calls; if the model ignores JSON formatting, the user still sees the raw reply and nothing invalid is saved.
Why the others were rejected: Two LLM calls double response time and rate-limit usage.
Cost of this choice / when to revisit: Occasional models may output prose instead of JSON; revisit if switching to a model that supports strict `response_format` JSON schemas.

## D-13: Knowledge ingestion — 1000-char chunks with 200 overlap and data-only prompt boundary
Date: 2026-12-30
Status: Accepted
Problem: Need to index uploaded PDFs and TXT files per page, retrieve relevant excerpts with keyword search, and prevent prompt injection from document text.
Options considered: Full-page text in prompt vs. ~1000-char overlapping chunks; raw text injection vs. `<document_excerpts>` passive-data boundary.
Chosen: ~1000-character chunks with 200-character overlap, stopword-filtered word-overlap scoring (top 4), and explicit `<document_excerpts>` system-prompt framing.
Why: 1000-char chunks keep prompts compact and focused; 200-char overlap prevents splitting a sentence/concept right at a boundary; wrapping excerpts as passive data reduces risk of instructions inside PDFs hijacking the model.
Why the others were rejected: Sending entire pages blows up token limits on dense PDFs; zero overlap loses context across chunk boundaries.
Cost of this choice / when to revisit: Pure keyword overlap misses synonyms (e.g., "ER diagram" vs "entity relationship"); revisit in the optional post-Step-9 embedding comparison.

## D-14: Task planning — Explicit approval gate before saving
Date: 2026-12-30
Status: Accepted
Problem: The model can propose study tasks, but unreviewed AI suggestions could have wrong dates or unwanted items.
Options considered: Auto-save tasks from `/chat` vs. return `proposed_tasks` for editing and require `POST /tasks` approval.
Chosen: Return `proposed_tasks` in `/chat`, render editable title/date inputs in the UI, and persist only when the user clicks "Approve & Save" (`POST /tasks`).
Why: Gives the student full control over their schedule and prevents unwanted or past-dated tasks from polluting the database and calendar export.
Why the others were rejected: Auto-saving forces the user to manually delete bad suggestions.
Cost of this choice / when to revisit: Requires one extra click to approve; acceptable and desirable for a study planner.

## D-15: Calendar export — RFC 5545 all-day VEVENTs with stable UIDs
Date: 2026-12-30
Status: Accepted
Problem: Need to export open study tasks into an `.ics` file that imports cleanly into Google Calendar, Outlook, and Apple Calendar.
Options considered: Timed 1-hour events vs. all-day `VALUE=DATE` events; random UUIDs vs. stable `task-{id}` UIDs.
Chosen: All-day `VEVENT`s (`DTSTART;VALUE=DATE` and exclusive `DTEND;VALUE=DATE` = due + 1 day), CRLF line endings, escaped text, and stable `UID:task-{id}@study-assistant.local`.
Why: Tasks only have a due date (`YYYY-MM-DD`), not a clock time; stable UIDs let calendar apps update existing events on re-import instead of creating duplicates.
Why the others were rejected: Random UUIDs duplicate events every time the user re-exports; LF-only line endings violate RFC 5545.
Cost of this choice / when to revisit: Cannot set specific study hours; revisit if task time-slots are added later.

## D-16: Semantic retrieval — Embeddings via /embeddings + SQLite JSON + cosine similarity
Date: 2026-12-30
Status: Accepted
Problem: Keyword overlap search misses synonyms and paraphrased study questions (e.g., "avoid duplicate data" vs "BCNF removes redundancy").
Options considered: External vector database (Chroma/FAISS) vs. OpenAI-compatible `/embeddings` stored as JSON in SQLite with pure-Python cosine similarity and keyword fallback.
Chosen: Store embedding vectors from `llm.embed()` (`gemini-embedding-001` / `LLM_EMBED_MODEL`) in `chunks.embedding` in SQLite, rank by `cosine_similarity()`, and fall back to keyword search when embeddings are unavailable.
Why: Keeps the single-file SQLite architecture intact with zero new dependencies, while enabling semantic retrieval and direct A/B comparison against the Step 9 keyword baseline.
Why the others were rejected: External vector DBs add extra infrastructure for a few hundred study chunks.
Cost of this choice / when to revisit: Linear scan over chunks in Python slows down past ~10,000 chunks; revisit with `sqlite-vec` or FAISS if scaling to large textbooks.

## D-17: Google Calendar sync — Direct REST API with explicit user confirmation
Date: 2026-12-30
Status: Accepted
Problem: Need optional live Google Calendar event creation while keeping explicit approval before writing and preserving `.ics` export.
Options considered: Full `google-api-python-client` + local OAuth server vs. direct REST `POST` to `/calendars/{id}/events` with `GOOGLE_CALENDAR_ACCESS_TOKEN` and a browser confirmation gate.
Chosen: Direct REST `POST` in `actions.py` triggered only by an explicit `POST /calendar/google/sync` after `window.confirm()`.
Why: Matches our zero-SDK HTTP style (`D-10`), keeps `.ics` export intact, and guarantees no events are written without explicit user approval.
Why the others were rejected: `google-api-python-client` pulls in heavy Google discovery dependencies for a single `POST` endpoint.
Cost of this choice / when to revisit: Short-lived OAuth access tokens expire after ~1 hour and must be refreshed manually unless a full OAuth refresh flow is added later.

## D-18: Dorota HUD, multimodal /vision object scan, and Web Audio clap-wake
Date: 2026-12-30
Status: Accepted
Problem: User wants a Stark-style cyan HUD with live progress gauges, webcam object recognition, and clap-twice hands-free wake.
Options considered: Separate local YOLO/OpenCV models + PyAudio daemon vs. browser WebRTC/Web Audio + multimodal OpenAI-compatible `/chat/completions` (`ask_vision`).
Chosen: Cyan HUD in plain CSS/SVG, browser `getUserMedia` webcam capture -> `POST /vision` -> `ask_vision()`, and browser `AudioContext` double-clap wake.
Why: Zero new Python native dependencies (no OpenCV/PyAudio wheel issues on Windows), works directly with `gemini-3.5-flash-lite` multimodal input, and keeps the codebase modular and testable.
Why the others were rejected: Local YOLO/PyAudio add heavy native builds and platform-specific mic drivers.
Cost of this choice / when to revisit: Browser tab must stay open with mic/camera permission granted; revisit with a native Windows tray daemon if background wake when the browser is closed is required.

## D-19: Seamless voice loop, female voice selection, and voice-triggered vision
Date: 2026-12-30
Status: Accepted
Problem: Clicking Speak/Scan on every turn breaks the hands-free JARVIS experience shown in the reference video, and the default browser TTS voice may be male.
Options considered: External TTS service (ElevenLabs) vs. browser `speechSynthesis` voice picker with female-voice auto-selection, plus client-side intent routing for vision and sleep commands.
Chosen: Auto-select a female `speechSynthesis` voice (with a selector dropdown), keep `handsFreeActive` looping until a sleep phrase ("goodbye dorota" / "close yourself"), and auto-start the camera + `/vision` scan on visual phrases ("in my hand", "what is this", "scan this").
Why: Zero extra API keys or latency, immediate hands-free flow matching the reference video, and easy to swap in a custom TTS endpoint later if desired.
Why the others were rejected: External TTS adds cost and network latency per spoken sentence.
Cost of this choice / when to revisit: Relies on voices installed in Windows/Chrome; revisit if the student provides a custom voice-cloning API/sample.

## D-20: Read-only email reader — Built-in imaplib with App Password
Date: 2026-12-30
Status: Accepted
Problem: User wants Dorota to keep track of and read emails aloud when asked, without risking sending emails or adding heavy OAuth flows.
Options considered: Gmail REST API OAuth2 vs. Python built-in `imaplib.IMAP4_SSL` in read-only mode (`readonly=True`).
Chosen: `email_reader.py` using `imaplib.IMAP4_SSL` (`INBOX`, `readonly=True`) with `IMAP_HOST`, `IMAP_USER`, and `IMAP_PASSWORD` (App Password) in `.env`.
Why: Zero new dependencies, works with Gmail/Outlook/Yahoo IMAP, never modifies or sends emails, and keeps credentials out of Git.
Why the others were rejected: Full Gmail OAuth2 requires Google Cloud verification and token refresh plumbing.
Cost of this choice / when to revisit: Requires generating an App Password in Gmail/Outlook security settings; revisit if full Gmail search/labels or reply drafting is needed later.

## D-21: Always-on convenience — Windows Startup shortcut + idempotent launcher
Date: 2026-12-30
Status: Accepted
Problem: User wants Dorota ready automatically when opening/logging into their Windows laptop.
Options considered: Windows Task Scheduler / Windows Service vs. a Startup-folder `.lnk` shortcut calling an idempotent `.bat` launcher.
Chosen: `start_dorota.bat` (checks if port 8000 is already listening, launches `uvicorn` minimized, opens `http://127.0.0.1:8000/`) plus `install_startup.ps1` to register it in the user's Startup folder.
Why: No admin privileges required, easy to inspect and remove, and avoids duplicate server instances if run twice.
Why the others were rejected: Windows Services run in Session 0 without easy access to user browser/mic permissions.
Cost of this choice / when to revisit: Browser still requires one click to enable `Clap Wake: ON` per session due to browser microphone security policy.

## D-22: Screen vision (getDisplayMedia) and whitelisted app/URL launcher
Date: 2026-12-30
Status: Accepted
Problem: User wants Dorota to see what is on their screen and open common apps/websites by voice without exposing arbitrary shell execution.
Options considered: Unrestricted `subprocess(..., shell=True)` vs. explicit whitelist dictionary (`launcher.py` with `shell=False`) + browser `getDisplayMedia` screen capture.
Chosen: Explicit `ALLOWED_URLS` and `ALLOWED_APPS` whitelist in `launcher.py` (`shell=False`), plus browser `getDisplayMedia` -> `POST /vision`.
Why: Prevents command injection from voice/LLM text while supporting everyday study workflows ("Open YouTube", "Open VS Code", "What's on my screen?").
Why the others were rejected: Passing free-form voice text to a shell is a critical security risk.
Cost of this choice / when to revisit: Only whitelisted apps/sites can be launched; new apps are added explicitly to `launcher.py`.

## D-23: Whitelisted app closing (taskkill) and tracked browser-tab closing
Date: 2026-12-30
Status: Accepted
Problem: User wants Dorota to close opened websites and desktop apps by voice.
Options considered: Unfiltered `taskkill` vs. whitelisted `CLOSEABLE_APPS` (`taskkill /IM ... /F`, `shell=False`) plus browser-tracked `window.open()` tab handles (`openedSiteTabs[key].close()`).
Chosen: Track opened website tabs in JS so `close <site>` closes only that tab, and use `POST /close` -> `launcher.close_target()` for whitelisted desktop apps (excluding `explorer.exe`).
Why: Windows cannot close a single tab inside an external browser safely, so tracking `window.open` handles gives clean per-site closing while `CLOSEABLE_APPS` protects critical system processes.
Why the others were rejected: Killing `chrome.exe` for one website would wipe all unrelated tabs.
Cost of this choice / when to revisit: Tabs opened manually before Dorota opened them cannot be closed individually by browser JS security rules.

## D-24: System-wide Windows voice listener (voice_daemon.py)
Date: 2026-12-30
Status: Accepted
Problem: Browser SpeechRecognition is suspended by Chrome/Edge whenever the user switches to a different tab or minimizes the Dorota window.
Options considered: Browser-only Web Speech API vs. a lightweight Python background listener (`SpeechRecognition` + `pyaudio` + `pyttsx3`) forwarding `"Dorota ..."` commands to the local FastAPI server.
Chosen: `voice_daemon.py` running alongside `uvicorn`, listening globally for `"Dorota ..."`, routing to `/launch`, `/close`, `/emails`, or `/chat`, and speaking replies via Windows SAPI5 (`pyttsx3`).
Why: Works across every browser tab, app, and minimized state while reusing all existing FastAPI routes and SQLite state.
Why the others were rejected: Browser tabs cannot bypass Chrome's background-tab mic suspension.
Cost of this choice / when to revisit: Adds 3 Python dependencies (`SpeechRecognition`, `pyaudio`, `pyttsx3`); if both browser listening and `voice_daemon.py` run at the same time on the Dorota tab, mute one or use `voice_daemon.py` for global control.

## D-25: Real-time weather, IP location, and RSS news without extra API keys
Date: 2026-12-31
Status: Accepted
Problem: User wants live weather, location, and news updates in Maya without setting up paid third-party news/weather API keys.
Options considered: Paid weather/news APIs vs. Open-Meteo (free no-key weather/geocoding), `ipapi.co` (IP location), and Google News RSS (`xml.etree.ElementTree`).
Chosen: `live_info.py` with `/weather`, `/location`, and `/news` endpoints routed directly from both the HUD and `voice_daemon.py`.
Why: Zero extra keys in `.env`, fast direct HTTP responses, and easy to mock in tests.
Why the others were rejected: Extra API keys add onboarding friction for a student project.
Cost of this choice / when to revisit: IP geolocation is city-level (may reflect ISP hub rather than exact GPS); revisit if exact browser GPS coordinates are needed.

## D-26: Site-specific search URLs and draft-only email generation
Date: 2026-12-31
Status: Accepted
Problem: User wants to search inside YouTube, LinkedIn (including LinkedIn Jobs), Google, and GitHub by voice, and draft emails without auto-sending.
Options considered: Browser automation (Playwright) vs. direct URL search templates (`launcher.search_site`) + LLM email drafting (`POST /emails/draft`).
Chosen: Safe URL-encoded search templates in `launcher.py` and draft-only email composition in `app.py` (never auto-sending).
Why: Opens results directly in the user's logged-in browser in one step with zero brittle DOM selectors, and preserves the v1 safety rule against sending emails automatically.
Why the others were rejected: Playwright adds heavy browser binaries and breaks when site layouts change.
Cost of this choice / when to revisit: Email drafts are displayed/spoken for review rather than sent via SMTP; revisit only if explicit send-with-approval is requested later.

## D-27: Neural TTS — Server-side edge-tts (en-GB-SoniaNeural) with browser fallback
Date: 2026-12-31
Status: Accepted
Problem: Browser `speechSynthesis` varies across devices/phones, sounds robotic, and suffers from Chrome's 15-second cutoff and mid-sentence clipping after `cancel()`.
Options considered: Paid ElevenLabs API vs. free `edge-tts` (`en-GB-SoniaNeural`) streamed as `audio/mpeg` from `POST /tts` with browser fallback.
Chosen: `POST /tts` using `edge-tts` (`en-GB-SoniaNeural` default) played as a single HTML5 `<audio>` stream with a generation counter (`speechGeneration`) to prevent overlapping or clipped replies.
Why: Consistent, natural British female voice across desktop, Render, and mobile phones with zero extra API keys.
Why the others were rejected: Paid TTS APIs add billing/rate-limit risk for a public portfolio demo.
Cost of this choice / when to revisit: Adds ~300ms TTS synthesis latency per reply; falls back to browser TTS automatically if offline.

## D-28: CI/CD — GitHub Actions pytest workflow alongside Render auto-deploy
Date: 2026-12-31
Status: Accepted
Problem: Render provides Continuous Deployment on push, but there is no automated test gate verifying every commit on a clean Linux environment.
Options considered: Manual local pytest only vs. GitHub Actions CI (`.github/workflows/ci.yml`) running `pytest -v` on every push/PR to `main`.
Chosen: GitHub Actions workflow on `ubuntu-latest` installing `requirements-web.txt` + test dependencies (excluding `pyaudio`, which requires native PortAudio headers and is not used in mocked tests).
Why: Guarantees all 58 tests pass on Linux before/alongside Render deployment with zero manual effort.
Why the others were rejected: Manual-only testing risks pushing regressions after future edits.
Cost of this choice / when to revisit: Free for public GitHub repos; add `portaudio19-dev` only if hardware-mic integration tests are added later.

## D-29: Timed voice session reminders and downloadable PDF day plans
Date: 2026-12-31
Status: Accepted
Problem: User wants Maya to call out session reminders at a scheduled time and generate a downloadable PDF when planning a day.
Options considered: Paid Twilio phone-call API vs. browser `HH:MM` voice + Notification scheduler (`remind_at` column in `tasks`), and `fpdf2` (`GET /plan.pdf`) for pure-Python PDF generation.
Chosen: Optional `remind_at` (`HH:MM`) on tasks with a 15-second HUD voice/notification checker, plus `GET /plan.pdf` using `fpdf2`.
Why: Zero extra paid APIs, works across Windows and Render Linux, and keeps human-in-the-loop approval before saving tasks.
Why the others were rejected: Twilio voice calls require paid phone numbers and billing.
Cost of this choice / when to revisit: Voice reminders require the HUD browser tab to be open; revisit with web push or Twilio only if off-browser phone calls are needed.
