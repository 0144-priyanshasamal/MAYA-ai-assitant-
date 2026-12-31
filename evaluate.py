"""Reproducible evaluation script for Step 9.

Runs against your configured .env LLM and a temporary SQLite database so it
never modifies assistant.db. Prints real measured results, including failures.
"""

import os
import tempfile
import time

from dotenv import load_dotenv
from fastapi.testclient import TestClient

load_dotenv()

import app as app_module  # noqa: E402
import db  # noqa: E402

SAMPLE_DOC = (
    "Page 1: DBMS Syllabus. Unit 1 covers ER diagrams, relational algebra, and SQL joins.\n"
    "Page 2: Unit 2 covers Normalization: 1NF, 2NF, 3NF (removes transitive dependency), and BCNF.\n"
    "Page 3: Unit 3 covers Transactions, ACID properties (Atomicity, Consistency, Isolation, Durability), and Two-Phase Locking.\n"
    "Page 4: Unit 4 covers Indexing, B+ Trees, and Hash-based indexing.\n"
)

DOC_QUESTIONS = [
    ("What does Unit 1 cover?", "ER diagrams", "1"),
    ("What does 3NF remove?", "transitive dependency", "2"),
    ("What are the ACID properties?", "Atomicity", "3"),
    ("What tree structure is in Unit 4?", "B+ Trees", "4"),
    ("What is the capital of Mars?", "not found", ""),
]

MEMORY_FACTS = [
    "My name is Asha",
    "I am studying B.Tech Computer Science",
    "I am weak in DBMS",
    "My DBMS exam is on 2027-01-15",
    "I prefer short bullet-point explanations",
    "My project topic is AI Study Assistant",
    "I study best in the evening",
    "My Operating Systems lab is on Wednesday",
    "I use Windows 11",
    "My roll number is CS2026",
    "I want to revise Normalization first",
    "My Computer Networks quiz is next week",
    "I am targeting 90 percent in finals",
    "I already finished SQL joins",
    "My viva is in January",
]


def run_evaluation() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["DB_PATH"] = os.path.join(tmpdir, "eval.db")
        db.init_db()
        client = TestClient(app_module.app)

        # 1. Document upload + sample questions
        res = client.post(
            "/upload",
            files={"file": ("dbms_syllabus.txt", SAMPLE_DOC.encode("utf-8"), "text/plain")},
        )
        print("Upload status:", res.status_code)

        timings = []
        doc_correct = 0
        for question, expected_kw, expected_page in DOC_QUESTIONS:
            t0 = time.perf_counter()
            r = client.post("/chat", json={"message": question})
            dt = time.perf_counter() - t0
            timings.append(dt)
            reply = r.json().get("reply", "") if r.status_code == 200 else f"HTTP {r.status_code}"
            ok = expected_kw.lower() in reply.lower() and (
                not expected_page or expected_page in reply
            )
            doc_correct += int(ok)
            print(f"[Doc {'PASS' if ok else 'FAIL'}] {question} -> {reply[:90]} ({dt:.2f}s)")

        # 2. Memory recall (15 facts)
        for fact in MEMORY_FACTS:
            db.add_memory(fact)

        # Clear chat history to ensure recall comes from memories table, not recent messages
        db.clear_messages()
        r_mem = client.post("/chat", json={"message": "List what you know about my exam, weak subject, and study preferences."})
        mem_reply = r_mem.json().get("reply", "") if r_mem.status_code == 200 else ""
        print("\n[Memory Recall Sample Reply]:", mem_reply)

        # 3. Response time summary (pad to 20 requests if needed)
        while len(timings) < 20:
            t0 = time.perf_counter()
            client.post("/chat", json={"message": "Give me one quick DBMS tip."})
            timings.append(time.perf_counter() - t0)

        avg_t = sum(timings) / len(timings)
        print(
            f"\n[Timings over {len(timings)} requests] "
            f"min={min(timings):.2f}s avg={avg_t:.2f}s max={max(timings):.2f}s"
        )
        print(f"[Sample Doc Score] {doc_correct}/{len(DOC_QUESTIONS)} passed")


if __name__ == "__main__":
    run_evaluation()
