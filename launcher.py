import ctypes
import os
import re
import shutil
import subprocess
import tempfile
import time
from urllib.parse import quote, quote_plus
import webbrowser

ALLOWED_URLS = {
    "youtube": ("YouTube", "https://www.youtube.com"),
    "google": ("Google", "https://www.google.com"),
    "github": ("GitHub", "https://github.com"),
    "gmail": ("Gmail", "https://mail.google.com"),
    "calendar": ("Google Calendar", "https://calendar.google.com"),
    "linkedin": ("LinkedIn", "https://www.linkedin.com"),
    "instagram": ("Instagram", "https://www.instagram.com"),
    "whatsapp": ("WhatsApp Web", "https://web.whatsapp.com"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com"),
    "gemini": ("Gemini", "https://gemini.google.com"),
    "drive": ("Google Drive", "https://drive.google.com"),
    "google drive": ("Google Drive", "https://drive.google.com"),
    "docs": ("Google Docs", "https://docs.google.com"),
    "meet": ("Google Meet", "https://meet.google.com"),
    "notion": ("Notion", "https://www.notion.so"),
    "leetcode": ("LeetCode", "https://leetcode.com"),
    "stackoverflow": ("Stack Overflow", "https://stackoverflow.com"),
    "stack overflow": ("Stack Overflow", "https://stackoverflow.com"),
    "spotify": ("Spotify", "https://open.spotify.com"),
    "netflix": ("Netflix", "https://www.netflix.com"),
    "reddit": ("Reddit", "https://www.reddit.com"),
    "x": ("X", "https://x.com"),
    "twitter": ("X", "https://x.com"),
    "discord": ("Discord", "https://discord.com/app"),
}

ALLOWED_APPS = {
    "calculator": ("Calculator", "calc.exe"),
    "calc": ("Calculator", "calc.exe"),
    "notepad": ("Notepad", "notepad.exe"),
    "paint": ("Paint", "mspaint.exe"),
    "explorer": ("File Explorer", "explorer.exe"),
    "files": ("File Explorer", "explorer.exe"),
    "vscode": ("VS Code", "code"),
    "vs code": ("VS Code", "code"),
    "chrome": ("Google Chrome", "chrome.exe"),
    "edge": ("Microsoft Edge", "msedge.exe"),
    "settings": ("Windows Settings", "ms-settings:"),
}

CLOSEABLE_APPS = {
    "calculator": ("Calculator", ["CalculatorApp.exe", "calc.exe"]),
    "calc": ("Calculator", ["CalculatorApp.exe", "calc.exe"]),
    "notepad": ("Notepad", ["notepad.exe"]),
    "paint": ("Paint", ["mspaint.exe"]),
    "vscode": ("VS Code", ["Code.exe"]),
    "vs code": ("VS Code", ["Code.exe"]),
    "chrome": ("Google Chrome", ["chrome.exe"]),
    "edge": ("Microsoft Edge", ["msedge.exe"]),
}


OPENED_SITE_PIDS: dict[str, int] = {}


def _find_browser_exe() -> str | None:
    for candidate in (
        "msedge.exe",
        "chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ):
        found = shutil.which(candidate)
        if found:
            return found
        if os.path.exists(candidate):
            return candidate
    return None


def open_target(raw_name: str) -> str:
    """Safely open a whitelisted website or local application (never shell=True)."""
    key = " ".join(raw_name.lower().strip().split())
    compact = key.replace(" ", "")
    if not key:
        raise ValueError("Specify an app or website to open.")

    lookup = key if key in ALLOWED_URLS else compact if compact in ALLOWED_URLS else None
    if lookup:
        label, url = ALLOWED_URLS[lookup]
        webbrowser.open(url)
        return f"Opening {label}."

    app_lookup = key if key in ALLOWED_APPS else compact if compact in ALLOWED_APPS else None
    if app_lookup:
        label, exe = ALLOWED_APPS[app_lookup]
        resolved = shutil.which(exe) or exe
        try:
            subprocess.Popen([resolved], shell=False)
        except OSError as exc:
            raise ValueError(f"Could not launch {label}: {exc}") from exc
        return f"Opening {label}."

    supported = ", ".join(sorted(set(ALLOWED_URLS) | set(ALLOWED_APPS)))
    raise ValueError(f"'{raw_name}' is not in the allowed list ({supported}).")


def _close_tab_by_title(label: str) -> bool:
    """Close an open browser tab whose window title matches label using Ctrl+W."""
    if os.name != "nt":
        return False

    user32 = ctypes.windll.user32
    needle = label.lower()

    def _window_title(hwnd: int) -> str:
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value

    fg = user32.GetForegroundWindow()
    target_hwnd = fg if needle in _window_title(fg).lower() else None

    if not target_hwnd:
        matches: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _enum_cb(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd) and needle in _window_title(hwnd).lower():
                matches.append(hwnd)
                return False
            return True

        user32.EnumWindows(_enum_cb, 0)
        if matches:
            target_hwnd = matches[0]
            # Briefly tap Alt so Windows allows SetForegroundWindow from a background server
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 0x0002, 0)
            user32.SetForegroundWindow(target_hwnd)
            time.sleep(0.15)

    if not target_hwnd:
        return False

    vk_control = 0x11
    vk_w = 0x57
    sc_ctrl = user32.MapVirtualKeyW(vk_control, 0)
    sc_w = user32.MapVirtualKeyW(vk_w, 0)
    keyeventf_keyup = 0x0002

    user32.keybd_event(vk_control, sc_ctrl, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(vk_w, sc_w, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(vk_w, sc_w, keyeventf_keyup, 0)
    time.sleep(0.03)
    user32.keybd_event(vk_control, sc_ctrl, keyeventf_keyup, 0)
    return True


def close_target(raw_name: str) -> str:
    """Safely close a whitelisted local Windows application or active site tab."""
    key = " ".join(raw_name.lower().strip().split())
    compact = key.replace(" ", "")
    if not key:
        raise ValueError("Specify an app to close.")

    url_lookup = key if key in ALLOWED_URLS else compact if compact in ALLOWED_URLS else None
    if url_lookup:
        label, _ = ALLOWED_URLS[url_lookup]
        if _close_tab_by_title(label):
            return f"Closed {label}."
        raise ValueError(f"Could not find an active {label} tab to close.")

    close_lookup = key if key in CLOSEABLE_APPS else compact if compact in CLOSEABLE_APPS else None
    if not close_lookup:
        supported = ", ".join(sorted(CLOSEABLE_APPS))
        raise ValueError(
            f"Cannot close '{raw_name}' externally. Closeable apps: {supported}."
        )

    label, exes = CLOSEABLE_APPS[close_lookup]
    closed_any = False
    for exe in exes:
        res = subprocess.run(
            ["taskkill", "/IM", exe, "/F"],
            shell=False,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            closed_any = True

    if not closed_any:
        raise ValueError(f"{label} is not currently running.")
    return f"Closed {label}."


def search_site(query: str, site: str) -> str:
    """Open a whitelisted site's search results page for the given query."""
    clean_query = query.strip()
    if not clean_query:
        raise ValueError("Specify what you want to search for.")

    key = " ".join(site.lower().strip().split()).replace(" ", "")
    if key == "youtube":
        url = f"https://www.youtube.com/results?search_query={quote_plus(clean_query)}"
        webbrowser.open(url)
        return f"Searching YouTube for {clean_query}."

    if key == "linkedin":
        is_job = bool(re.search(r"\bjobs?\b", clean_query, re.IGNORECASE))
        cleaned = re.sub(r"\bjobs?\b(\s+(?:on|in|for))?", "", clean_query, flags=re.IGNORECASE).strip()
        final_q = cleaned or clean_query
        if is_job:
            url = f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(final_q)}"
            webbrowser.open(url)
            return f"Searching LinkedIn jobs for {final_q}."
        url = f"https://www.linkedin.com/search/results/all/?keywords={quote_plus(final_q)}"
        webbrowser.open(url)
        return f"Searching LinkedIn for {final_q}."

    search_urls = {
        "google": ("Google", f"https://www.google.com/search?q={quote_plus(clean_query)}"),
        "github": ("GitHub", f"https://github.com/search?q={quote_plus(clean_query)}"),
        "spotify": ("Spotify", f"https://open.spotify.com/search/{quote(clean_query)}"),
        "netflix": ("Netflix", f"https://www.netflix.com/search?q={quote_plus(clean_query)}"),
        "reddit": ("Reddit", f"https://www.reddit.com/search/?q={quote_plus(clean_query)}"),
    }
    if key in search_urls:
        label, url = search_urls[key]
        webbrowser.open(url)
        return f"Searching {label} for {clean_query}."

    raise ValueError(f"Search is not supported for '{site}'.")
