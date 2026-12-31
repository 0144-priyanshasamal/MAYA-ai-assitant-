"""System-wide Windows voice listener for Dorota.

Listens globally for the wake word "Dorota" even when you are in other
browser tabs, full-screen apps, or when the HUD window is minimized.
"""

import base64
import io
import re
import sys
import threading
import time

from PIL import ImageGrab
import pyttsx3
import requests
import speech_recognition as sr

BASE_URL = "http://127.0.0.1:8000"

_WAKE_RE = re.compile(
    r"\b(?:maya|maia|mya)\b[,:\s]*(.*)",
    re.IGNORECASE,
)
_OPEN_RE = re.compile(
    r"^\s*(?:(?:please|can\s+you|could\s+you|would\s+you|will\s+you)\s+)*(?:open|launch|start)\s+(?:the\s+)?(.+?)[.!?]*$",
    re.IGNORECASE,
)
_CLOSE_RE = re.compile(
    r"^\s*(?:(?:please|can\s+you|could\s+you|would\s+you|will\s+you)\s+)*(?:close|exit|quit)\s+(?:the\s+)?(.+?)[.!?]*$",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(
    r"\b(read\s+(my\s+)?emails?|check\s+(my\s+)?(email|emails|inbox)|latest\s+emails?|any\s+new\s+emails?)\b",
    re.IGNORECASE,
)
_WEATHER_RE = re.compile(
    r"\bweather(?:\s+in\s+([a-zA-Z\s]+))?\b",
    re.IGNORECASE,
)
_LOCATION_RE = re.compile(
    r"\b(where\s+am\s+i|my\s+(current\s+)?location)\b",
    re.IGNORECASE,
)
_NEWS_RE = re.compile(
    r"\b(?:latest\s+|live\s+|top\s+)?news(?:\s+(?:about|on)\s+([a-zA-Z0-9\s]+))?\b",
    re.IGNORECASE,
)
_SEARCH_RE = re.compile(
    r"^\s*(?:(?:please|can\s+you|could\s+you)\s+)*(?:search|find|look\s+up)\s+(?:for\s+)?(.+?)\s+(?:on|in)\s+([a-zA-Z\s]+?)[.!?]*$",
    re.IGNORECASE,
)
_DRAFT_EMAIL_RE = re.compile(
    r"\b(draft|write|compose)\s+(?:an?\s+)?email\b",
    re.IGNORECASE,
)
_SCREEN_RE = re.compile(
    r"\b(what('s|\s+is)\s+on\s+(my\s+)?screen|scan\s+(my\s+)?screen|look\s+at\s+(my\s+)?screen|read\s+(my\s+)?screen|check\s+(my\s+)?screen|see\s+(my\s+)?screen)\b",
    re.IGNORECASE,
)


def _clean_target(raw: str) -> str:
    return re.sub(
        r"\s+(?:tab|page|window|app|website|site|for\s+me|please)+$",
        "",
        raw.strip(),
        flags=re.IGNORECASE,
    ).strip()


def capture_screen_data_url() -> str:
    """Capture the Windows screen as a resized JPEG data URL."""
    img = ImageGrab.grab()
    if img.width > 1280:
        ratio = 1280 / img.width
        img = img.resize((1280, int(img.height * ratio)))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=80)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def extract_wake_command(transcript: str) -> str | None:
    """Return the command following 'Dorota', or None if the wake word wasn't spoken."""
    match = _WAKE_RE.search(transcript)
    if not match:
        return None
    return match.group(1).strip()


def route_command(command: str, base_url: str = BASE_URL) -> str:
    """Route a wake-word command to Dorota's local FastAPI server."""
    clean = command.strip()
    if not clean:
        return "Yes? How can I help?"

    open_match = _OPEN_RE.match(clean)
    if open_match:
        target = _clean_target(open_match.group(1))
        print(f"[Route -> /launch] {target}")
        res = requests.post(f"{base_url}/launch", json={"target": target}, timeout=15)
        data = res.json()
        return data.get("reply") or data.get("detail", "Could not open target.")

    search_match = _SEARCH_RE.match(clean)
    if search_match:
        query = search_match.group(1).strip()
        site = _clean_target(search_match.group(2))
        print(f"[Route -> /search] {site}: {query}")
        res = requests.post(
            f"{base_url}/search", json={"query": query, "site": site}, timeout=15
        )
        data = res.json()
        return data.get("reply") or data.get("detail", "Could not search site.")

    if _DRAFT_EMAIL_RE.search(clean):
        print("[Route -> /emails/draft]")
        res = requests.post(
            f"{base_url}/emails/draft", json={"instruction": clean}, timeout=35
        )
        data = res.json()
        return data.get("reply") or data.get("detail", "Could not draft email.")

    close_match = _CLOSE_RE.match(clean)
    if close_match:
        target = _clean_target(close_match.group(1))
        print(f"[Route -> /close] {target}")
        res = requests.post(f"{base_url}/close", json={"target": target}, timeout=15)
        data = res.json()
        return data.get("reply") or data.get("detail", "Could not close target.")

    if _SCREEN_RE.search(clean):
        print("[Route -> /vision (screen)]")
        data_url = capture_screen_data_url()
        res = requests.post(
            f"{base_url}/vision",
            json={"image_data_url": data_url, "prompt": clean},
            timeout=35,
        )
        data = res.json()
        return data.get("reply") or data.get("detail", "Screen scan failed.")

    if _EMAIL_RE.search(clean):
        res = requests.get(f"{base_url}/emails?limit=5", timeout=20)
        data = res.json()
        if not res.ok:
            return data.get("detail", "Could not read emails.")
        emails = data.get("emails", [])
        if not emails:
            return "Your inbox is empty."
        parts = [f"You have {len(emails)} recent emails."]
        for idx, item in enumerate(emails[:3], start=1):
            parts.append(f"Email {idx} from {item['from']}, subject: {item['subject']}.")
        return " ".join(parts)

    weather_match = _WEATHER_RE.search(clean)
    if weather_match:
        city = (weather_match.group(1) or "").strip()
        params = {"city": city} if city else {}
        res = requests.get(f"{base_url}/weather", params=params, timeout=15)
        data = res.json()
        return data.get("reply") or data.get("detail", "Could not fetch weather.")

    if _LOCATION_RE.search(clean):
        res = requests.get(f"{base_url}/location", timeout=15)
        data = res.json()
        return data.get("reply") or data.get("detail", "Could not determine location.")

    news_match = _NEWS_RE.search(clean)
    if news_match:
        topic = (news_match.group(1) or "").strip()
        params = {"topic": topic} if topic else {}
        res = requests.get(f"{base_url}/news", params=params, timeout=15)
        data = res.json()
        return data.get("reply") or data.get("detail", "Could not fetch news.")

    res = requests.post(f"{base_url}/chat", json={"message": clean}, timeout=35)
    data = res.json()
    if not res.ok:
        return data.get("detail", "Request failed.")
    return data.get("reply", "")


def _init_tts():
    try:
        import comtypes

        comtypes.CoInitialize()
    except Exception:
        pass
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 190)
        for voice in engine.getProperty("voices") or []:
            if "zira" in voice.name.lower() or "female" in voice.name.lower():
                engine.setProperty("voice", voice.id)
                break
        return engine
    except Exception as exc:
        print(f"[Maya TTS warning] pyttsx3 unavailable ({exc}); using fallback.")
        return None


def speak(engine, text: str) -> None:
    if not text:
        return
    print(f"[Maya] {text}")
    if engine is not None:
        try:
            engine.say(text)
            engine.runAndWait()
            return
        except Exception:
            pass
    # Safe fallback using Windows System.Speech if pyttsx3 fails in a background thread
    try:
        import os
        import subprocess

        env = os.environ.copy()
        env["MAYA_SAY"] = text
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.SelectVoiceByHints('Female'); "
                "$s.Speak($env:MAYA_SAY)",
            ],
            env=env,
            shell=False,
            capture_output=True,
            timeout=15,
        )
    except Exception:
        pass


def main() -> None:
    recognizer = sr.Recognizer()
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold = 0.45
    recognizer.non_speaking_duration = 0.35
    tts = _init_tts()

    try:
        with sr.Microphone() as source:
            print("[Maya Global Listener] Calibrating microphone...")
            recognizer.adjust_for_ambient_noise(source, duration=0.4)
            print(
                f"[Maya Global Listener] Ready (threshold={int(recognizer.energy_threshold)})! "
                "Say 'Maya ...' from any tab or app."
            )
            awake_until = 0.0

            while True:
                try:
                    audio = recognizer.listen(source, timeout=5, phrase_time_limit=10)
                except sr.WaitTimeoutError:
                    continue
                except KeyboardInterrupt:
                    break

                try:
                    transcript = recognizer.recognize_google(audio)
                except sr.UnknownValueError:
                    continue
                except sr.RequestError as exc:
                    print(f"[Speech Error] {exc}")
                    continue

                print(f"[Heard] {transcript}")
                cmd = extract_wake_command(transcript)
                if cmd is None:
                    if time.monotonic() <= awake_until:
                        cmd = transcript.strip()
                    else:
                        continue

                print(f"[You] {transcript}")
                if cmd == "":
                    awake_until = time.monotonic() + 12.0
                    speak(tts, "Yes? How can I help?")
                    continue

                if re.match(r"^(stop\s+daemon|exit\s+daemon|quit\s+daemon)$", cmd, re.I):
                    speak(tts, "Global listener shutting down.")
                    break

                try:
                    reply = route_command(cmd)
                except requests.RequestException as exc:
                    reply = f"Cannot reach Maya server: {exc}"
                awake_until = time.monotonic() + 12.0
                speak(tts, reply)
    except Exception as exc:
        print(f"[Maya Global Listener Error] {exc}")


_daemon_started = False


def start_background_listener() -> None:
    """Start the global voice listener once in a background daemon thread."""
    global _daemon_started
    if _daemon_started:
        return
    _daemon_started = True
    thread = threading.Thread(target=main, daemon=True)
    thread.start()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
