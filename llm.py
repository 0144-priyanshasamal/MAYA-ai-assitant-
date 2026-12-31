import json
import os
import re
import time

import requests


class LLMError(Exception):
    """Raised when the LLM configuration, network, or API response fails."""


def ask(messages: list[dict[str, str]], timeout: float = 30.0) -> str:
    """Send chat messages to an OpenAI-compatible /chat/completions endpoint."""
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()

    if not base_url or not api_key or not model or api_key == "your-api-key-here":
        raise LLMError(
            "Missing LLM settings: set LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL in .env."
        )

    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
    }

    response = None
    for attempt in range(2):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.Timeout as exc:
            raise LLMError("LLM request timed out. Please try again.") from exc
        except requests.RequestException as exc:
            raise LLMError(f"Network error contacting LLM: {exc}") from exc

        if response.status_code == 503 and attempt == 0:
            time.sleep(1.5)
            continue
        break

    if response.status_code in (401, 403):
        raise LLMError("LLM authentication failed. Check LLM_API_KEY in .env.")
    if response.status_code == 429:
        raise LLMError("LLM rate limit reached. Please wait a moment and try again.")
    if response.status_code == 503:
        raise LLMError("The AI model is temporarily busy (503). Please try again in a moment.")
    if response.status_code >= 400:
        raise LLMError(f"LLM API error ({response.status_code}): {response.text[:200]}")

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("Unexpected response format from LLM API.") from exc

    if not isinstance(content, str) or not content.strip():
        raise LLMError("LLM returned an empty response.")

    return content.strip()


def embed_batch(texts: list[str], timeout: float = 15.0) -> list[list[float] | None]:
    """Return embedding vectors for a batch of texts in one HTTP call."""
    if not texts:
        return []
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    embed_model = os.getenv("LLM_EMBED_MODEL", "").strip()
    if not embed_model:
        embed_model = (
            "gemini-embedding-001"
            if "generativelanguage.googleapis.com" in base_url
            else "text-embedding-3-small"
        )

    if not base_url or not api_key or api_key == "your-api-key-here":
        return [None] * len(texts)

    url = f"{base_url.rstrip('/')}/embeddings"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {"model": embed_model, "input": texts}

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if response.status_code >= 400:
            return [None] * len(texts)
        data = response.json()
        items = data.get("data", [])
        if len(items) == len(texts):
            return [[float(x) for x in item["embedding"]] for item in items]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        pass
    return [None] * len(texts)


def embed(text: str, timeout: float = 15.0) -> list[float] | None:
    """Return an embedding vector from {LLM_BASE_URL}/embeddings, or None if unavailable."""
    return embed_batch([text], timeout=timeout)[0]


def ask_vision(
    image_data_url: str,
    prompt: str = "What object am I showing? Identify it clearly and concisely.",
    timeout: float = 30.0,
) -> str:
    """Send a base64 image data URL + prompt to an OpenAI-compatible vision model."""
    if not image_data_url.startswith("data:image/"):
        raise LLMError("Invalid image format: expected a data:image/* URL.")

    base_url = os.getenv("LLM_BASE_URL", "").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()

    if not base_url or not api_key or not model or api_key == "your-api-key-here":
        raise LLMError(
            "Missing LLM settings: set LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL in .env."
        )

    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "You are Dorota, an AI assistant with computer vision. Identify objects accurately and concisely.",
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            },
        ],
    }

    response = None
    for attempt in range(2):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.Timeout as exc:
            raise LLMError("Vision request timed out. Please try again.") from exc
        except requests.RequestException as exc:
            raise LLMError(f"Network error contacting vision model: {exc}") from exc

        if response.status_code == 503 and attempt == 0:
            time.sleep(1.5)
            continue
        break

    if response.status_code in (401, 403):
        raise LLMError("LLM authentication failed. Check LLM_API_KEY in .env.")
    if response.status_code == 429:
        raise LLMError("LLM rate limit reached. Please wait a moment and try again.")
    if response.status_code == 503:
        raise LLMError("Vision model is temporarily busy (503). Please try again in a moment.")
    if response.status_code >= 400:
        raise LLMError(f"Vision API error ({response.status_code}): {response.text[:200]}")

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("Unexpected response format from vision model.") from exc

    if not isinstance(content, str) or not content.strip():
        raise LLMError("Vision model returned an empty response.")

    return content.strip()


def parse_model_json(raw: str) -> dict | None:
    """Parse and validate the expected JSON envelope from the model.

    Expected shape:
    {"reply": str, "memories": [str], "tasks": [{"title": str, "due": "YYYY-MM-DD"}]}
    Returns None if parsing or schema validation fails.
    """
    text = raw.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        data = json.loads(text)
    except ValueError:
        return None

    if not isinstance(data, dict):
        return None

    reply = data.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        return None

    memories = data.get("memories", [])
    if not isinstance(memories, list) or not all(isinstance(m, str) for m in memories):
        return None

    tasks = data.get("tasks", [])
    if not isinstance(tasks, list):
        return None
    clean_tasks = []
    for item in tasks:
        if not isinstance(item, dict):
            return None
        title = item.get("title")
        due = item.get("due")
        remind_at = item.get("remind_at", "")
        if not isinstance(title, str) or not isinstance(due, str) or not isinstance(remind_at, str):
            return None
        clean_tasks.append({
            "title": title.strip(),
            "due": due.strip(),
            "remind_at": remind_at.strip(),
        })

    return {
        "reply": reply.strip(),
        "memories": [m.strip() for m in memories if m.strip()],
        "tasks": clean_tasks,
    }
