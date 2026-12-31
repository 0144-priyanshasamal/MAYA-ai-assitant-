import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
import db
import knowledge

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "knowledge_test.db"))
    db.init_db()


def test_chunk_text_overlap():
    text = "a" * 1500
    chunks = knowledge.chunk_text(text, size=1000, overlap=200)
    assert len(chunks) == 2
    assert len(chunks[0]) == 1000
    assert chunks[0][-200:] == chunks[1][:200]


def test_upload_txt_and_replace_on_reupload():
    res1 = client.post(
        "/upload",
        files={"file": ("notes.txt", b"DBMS normalization BCNF 3NF", "text/plain")},
    )
    assert res1.status_code == 200
    assert res1.json()["doc"] == "notes.txt"
    assert res1.json()["chunks"] == 1

    # Re-upload same filename replaces old chunks
    res2 = client.post(
        "/upload",
        files={"file": ("notes.txt", b"Updated syllabus transactions ACID", "text/plain")},
    )
    assert res2.status_code == 200
    chunks = db.get_all_chunks()
    assert len(chunks) == 1
    assert "ACID" in chunks[0]["text"]


def test_upload_pdf_pages(monkeypatch):
    monkeypatch.setattr(
        knowledge,
        "extract_pages",
        lambda _name, _data: [
            (1, "Unit 1 Relational Model and SQL"),
            (2, "Unit 2 Normalization and BCNF"),
        ],
    )
    res = client.post(
        "/upload",
        files={"file": ("syllabus.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert res.status_code == 200
    assert res.json()["chunks"] == 2

    matches = knowledge.search_chunks("What is in BCNF?", top_k=4)
    assert len(matches) == 1
    assert matches[0]["page"] == 2
    assert matches[0]["doc"] == "syllabus.pdf"


def test_upload_rejects_unsupported_and_oversized():
    bad_ext = client.post(
        "/upload",
        files={"file": ("malware.exe", b"abc", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    too_big = client.post(
        "/upload",
        files={"file": ("big.txt", b"x" * (knowledge.MAX_FILE_BYTES + 1), "text/plain")},
    )
    assert too_big.status_code == 400


def test_delete_document():
    client.post(
        "/upload",
        files={"file": ("temp.txt", b"Deadlocks in OS", "text/plain")},
    )
    del_res = client.delete("/documents/temp.txt")
    assert del_res.status_code == 200
    assert db.get_all_chunks() == []


def test_chat_includes_matching_chunks(monkeypatch):
    client.post(
        "/upload",
        files={"file": ("dbms.txt", b"Third normal form removes transitive dependency.", "text/plain")},
    )
    captured = {}

    def fake_ask(messages):
        captured["system"] = messages[0]["content"]
        return json.dumps({
            "reply": "Third normal form removes transitive dependency (dbms.txt, page 1).",
            "memories": [],
            "tasks": [],
        })

    monkeypatch.setattr(app_module, "ask", fake_ask)
    res = client.post("/chat", json={"message": "What does third normal form remove?"})
    assert res.status_code == 200
    assert "dbms.txt, Page 1" in captured["system"]
    assert "page 1" in res.json()["reply"].lower()


def test_search_chunks_matches_filename_and_overview_fallback():
    res = client.post(
        "/upload",
        files={"file": ("resume.txt", b"Rahul Sharma B.Tech Computer Science", "text/plain")},
    )
    assert res.status_code == 200
    by_filename = knowledge.search_chunks("name in resume?", top_k=4)
    assert len(by_filename) == 1
    assert "Rahul Sharma" in by_filename[0]["text"]

    overview = knowledge.search_chunks("tell me about the file", top_k=4)
    assert len(overview) == 1


def test_embedding_search_ranks_by_cosine_similarity(monkeypatch):
    def fake_embed(text: str):
        lower = text.lower()
        if "bcnf" in lower or "duplicate" in lower:
            return [1.0, 0.0]
        return [0.0, 1.0]

    monkeypatch.setattr(knowledge.llm, "embed", fake_embed)
    monkeypatch.setattr(
        knowledge.llm,
        "embed_batch",
        lambda texts: [fake_embed(t) for t in texts],
    )

    client.post(
        "/upload",
        files={"file": ("os.txt", b"Process scheduling and deadlocks.", "text/plain")},
    )
    client.post(
        "/upload",
        files={"file": ("dbms.txt", b"BCNF removes redundancy.", "text/plain")},
    )

    # Zero keyword overlap between "avoid duplicate data" and "BCNF removes redundancy"
    results = knowledge.search_chunks("How do I avoid duplicate data?", top_k=1)
    assert len(results) == 1
    assert results[0]["doc"] == "dbms.txt"
