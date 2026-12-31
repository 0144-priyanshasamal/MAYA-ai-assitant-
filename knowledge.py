import io
import json
import math
import os
import re

from pypdf import PdfReader

import db
import llm

MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "did", "do",
    "does", "for", "from", "had", "has", "have", "how", "i", "in", "is",
    "it", "its", "me", "my", "of", "on", "or", "our", "she", "he", "so",
    "that", "the", "their", "them", "there", "these", "they", "this", "to",
    "us", "was", "we", "were", "what", "when", "where", "which", "who",
    "why", "will", "with", "you", "your",
}


def tokenize(text: str) -> set[str]:
    """Extract lowercase alphanumeric words, excluding common stop words."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 1 and w not in STOPWORDS}


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def chunk_text(text: str, size: int = 1000, overlap: int = 200) -> list[str]:
    """Split text into overlapping character chunks (~1000 chars, 200 overlap)."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    if len(cleaned) <= size:
        return [cleaned]

    chunks = []
    step = max(1, size - overlap)
    start = 0
    while start < len(cleaned):
        end = start + size
        chunks.append(cleaned[start:end])
        if end >= len(cleaned):
            break
        start += step
    return chunks


def extract_pages(filename: str, data: bytes) -> list[tuple[int, str]]:
    """Extract (page_number, text) pairs from a PDF or TXT file."""
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".txt":
        return [(1, data.decode("utf-8", errors="replace"))]
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        pages = []
        for page_num, page in enumerate(reader.pages, start=1):
            pages.append((page_num, page.extract_text() or ""))
        return pages
    raise ValueError("Only .pdf and .txt files are supported.")


def ingest_document(filename: str, data: bytes) -> tuple[str, int]:
    """Validate, extract, chunk, embed, and store a document."""
    safe_name = os.path.basename(filename or "").strip()
    if not safe_name:
        raise ValueError("Filename is required.")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("File exceeds the 10 MB limit.")

    pages = extract_pages(safe_name, data)
    raw_chunks: list[tuple[int, str]] = []
    for page_num, page_text in pages:
        for chunk in chunk_text(page_text):
            raw_chunks.append((page_num, chunk))

    if not raw_chunks:
        raise ValueError(
            "No readable text found in file (scanned image PDFs are not supported)."
        )

    vectors = llm.embed_batch([c for _, c in raw_chunks[:50]])
    if len(vectors) < len(raw_chunks):
        vectors.extend([None] * (len(raw_chunks) - len(vectors)))

    chunk_rows = [
        (page_num, chunk, json.dumps(vec) if vec is not None else None)
        for (page_num, chunk), vec in zip(raw_chunks, vectors)
    ]

    count = db.replace_document_chunks(safe_name, chunk_rows)
    return safe_name, count


def _keyword_search(query: str, all_chunks: list[dict], top_k: int) -> list[dict]:
    q_tokens = tokenize(query)
    if not q_tokens:
        return all_chunks[:top_k]

    scored = []
    for chunk in all_chunks:
        c_tokens = tokenize(f"{chunk['doc']} {chunk['text']}")
        score = len(q_tokens & c_tokens)
        if score > 0:
            scored.append((score, chunk))

    if not scored:
        overview_hints = {"pdf", "document", "documents", "file", "files", "summarize", "summary", "overview"}
        if q_tokens & overview_hints:
            return all_chunks[:top_k]
        return []

    scored.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [item[1] for item in scored[:top_k]]


def search_chunks(query: str, top_k: int = 4, mode: str = "auto") -> list[dict]:
    """Retrieve top_k chunks using semantic embeddings when available, else keywords."""
    all_chunks = db.get_all_chunks()
    if not all_chunks:
        return []

    if mode != "keyword":
        q_vec = llm.embed(query)
        embedded_chunks = [c for c in all_chunks if c.get("embedding")]
        if q_vec is not None and embedded_chunks:
            scored = []
            for chunk in embedded_chunks:
                try:
                    c_vec = json.loads(chunk["embedding"])
                    sim = cosine_similarity(q_vec, c_vec)
                    scored.append((sim, chunk))
                except (ValueError, TypeError):
                    continue
            if scored:
                scored.sort(key=lambda item: (-item[0], item[1]["id"]))
                return [item[1] for item in scored[:top_k]]

    return _keyword_search(query, all_chunks, top_k)


def format_chunks_for_prompt(chunks: list[dict]) -> str:
    """Format matched chunks as passive reference data."""
    if not chunks:
        return "None matched."
    parts = []
    for chunk in chunks:
        parts.append(
            f"[Source: {chunk['doc']}, Page {chunk['page']}]\n{chunk['text']}"
        )
    return "\n\n".join(parts)
