"""§14's evaluation harness: "Golden set of 50-100 question, expected answer
and expected source pairs... Run the set after any change to chunking,
models, prompts or weights." This set is 10 entries, not 50-100 - a modest,
real starter set built on a small controlled fixture, not a padded/fabricated
one. Targets (§14): retrieval recall@6 >= 0.85, groundedness >= 0.90,
"insufficient evidence" correctness >= 0.90, time-to-first-token (p95) < 3s.

Run from backend/: JWT_SECRET=t POSTGRES_USER=rag POSTGRES_PASSWORD=... \
    POSTGRES_HOST=localhost POSTGRES_PORT=5433 QDRANT_HOST=localhost \
    .venv/Scripts/python.exe tests/eval/run_eval.py

Note on time-to-first-token: this measures whole-call latency (we call
Ollama with stream=False everywhere - see model_router/gateway.py), not
true first-streamed-token latency. Reported as an approximation, not the
literal metric, since nothing in this build streams token-by-token yet.
"""

import json
import time
import uuid
from pathlib import Path

from langgraph.types import Command

from app.agent.graph import get_graph, init_graph, initial_state
from app.rag_pipeline.chunking.dispatcher import chunk_file
from app.rag_pipeline.indexing.qdrant_store import delete_source, index_chunks
from app.rag_pipeline.pipeline import retrieve

SOURCE_ID = "src_eval_fixture"
EVAL_USER_ID = str(uuid.UUID(int=0))  # fixed sentinel - no real user row needed, budget check is by id only

FIXTURE = {
    "app/payments.py": (
        "def charge_credit_card(amount, card_token):\n"
        '    """Charges a credit card via the payment gateway."""\n'
        "    return gateway.charge(amount, card_token)\n\n"
        "def refund_payment(payment_id):\n"
        '    """Issues a refund for a previous payment."""\n'
        "    return gateway.refund(payment_id)\n"
    ),
    "app/auth.py": (
        "def create_access_token(user_id, role):\n"
        '    """Creates a signed JWT access token for a user."""\n'
        '    return jwt.encode({"sub": user_id, "role": role}, SECRET)\n\n'
        "def verify_password(raw, hashed):\n"
        '    """Verifies a plaintext password against an argon2 hash."""\n'
        "    return hasher.verify(hashed, raw)\n"
    ),
    "docs/README.md": (
        "# Widget Factory\n\n## Installation\n\nRun pip install to set things up.\n\n"
        "## Refund Policy\n\nRefunds are processed within 5 business days of the request.\n"
    ),
}


def _setup_fixture() -> None:
    delete_source(SOURCE_ID)
    for path, content in FIXTURE.items():
        chunks = chunk_file(path, content, "acme/widgets")
        index_chunks(
            source_id=SOURCE_ID, repo="acme/widgets", commit_sha="eval", chunks=chunks,
            allowed_roles=["user"],
        )


def _run_chat_to_completion(question: str) -> tuple[dict, float]:
    """Invokes the real agent graph, auto-approving any HITL gate it hits -
    a deterministic stand-in for a human reviewer, only valid for automated
    eval, not a claim that human review is skippable in production (see
    agent/nodes/web_search_gate.py / review_gate.py for the real gates)."""
    thread_id = str(uuid.uuid4())
    state = initial_state(
        question=question, source_ids=[SOURCE_ID], allowed_roles=["user"],
        user_id=EVAL_USER_ID, session_id=thread_id, trace_id=thread_id,
    )
    config = {"configurable": {"thread_id": thread_id}}

    start = time.perf_counter()
    result = get_graph().invoke(state, config=config)
    for _ in range(5):  # safety cap on auto-resume loops
        interrupts = result.get("__interrupt__")
        if not interrupts:
            break
        kind = interrupts[0].value["kind"]
        resume_value = True if kind == "web_search" else {"status": "approved", "final_answer": None}
        result = get_graph().invoke(Command(resume=resume_value), config=config)
    latency_s = time.perf_counter() - start
    return result, latency_s


def main() -> None:
    import psycopg
    from psycopg.rows import dict_row

    from app.core.config import get_settings

    settings = get_settings()
    conn = psycopg.connect(settings.psycopg_database_url, autocommit=True, row_factory=dict_row)
    from langgraph.checkpoint.postgres import PostgresSaver

    saver = PostgresSaver(conn)
    saver.setup()
    init_graph(saver)

    _setup_fixture()

    golden_set = [
        json.loads(line)
        for line in Path(__file__).with_name("golden_set.jsonl").read_text().splitlines()
        if line.strip()
    ]

    recall_hits = recall_total = 0
    groundedness_scores: list[float] = []
    insufficient_correct = insufficient_total = 0
    latencies: list[float] = []

    for entry in golden_set:
        question = entry["question"]
        retrieved = retrieve(question, [SOURCE_ID], ["user"])
        retrieved_paths = {r["path"] for r in retrieved[:6]}

        if entry["answerable"]:
            recall_total += 1
            if entry["expected_source_path"] in retrieved_paths:
                recall_hits += 1

        try:
            result, latency_s = _run_chat_to_completion(question)
        except Exception as exc:  # noqa: BLE001 - one slow/failed call shouldn't abort the whole eval run
            print(f"[FAIL] {question!r} -> {type(exc).__name__}: {exc}")
            continue

        latencies.append(latency_s)

        if entry["answerable"]:
            if result["groundedness"] is not None:
                groundedness_scores.append(result["groundedness"])
        else:
            insufficient_total += 1
            if result["source_used"] == "NONE":
                insufficient_correct += 1

        print(f"[{'OK' if entry['answerable'] else 'N/A'}] {question!r} -> "
              f"source_used={result['source_used']} groundedness={result['groundedness']} "
              f"latency={latency_s:.1f}s")

    delete_source(SOURCE_ID)

    latencies.sort()
    p50 = latencies[len(latencies) // 2]
    p95 = latencies[int(len(latencies) * 0.95) if len(latencies) > 1 else -1]

    print("\n=== Results vs §14 targets ===")
    recall_at_6 = recall_hits / recall_total if recall_total else float("nan")
    print(f"Retrieval recall@6:            {recall_at_6:.2f}  (target >= 0.85)")
    avg_groundedness = sum(groundedness_scores) / len(groundedness_scores) if groundedness_scores else float("nan")
    print(f"Groundedness (avg):            {avg_groundedness:.2f}  (target >= 0.90)")
    insufficient_rate = insufficient_correct / insufficient_total if insufficient_total else float("nan")
    print(f"Insufficient-evidence correct: {insufficient_rate:.2f}  (target >= 0.90)")
    print(f"Latency p50 / p95 (whole-call, not TTFT): {p50:.1f}s / {p95:.1f}s  (target p95 < 3s, GPU/Groq)")


if __name__ == "__main__":
    main()
