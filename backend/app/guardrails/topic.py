"""Refuses personal, sensitive and off-topic questions before any search happens.
Clear cases are settled by rule; the rest are judged by a model."""
import re

from app.model_router.gateway import call_llm
from app.model_router.scorer import TaskSignals
from app.rag_pipeline.indexing.qdrant_store import source_paths

OFF_TOPIC_REFUSAL = "Sorry, I can help only with topics related to the repository."

_BLOCKED_RE = re.compile(
    r"\b(are you (married|single|human)|your (age|salary|religion|girlfriend|boyfriend|feelings)|"
    r"(my|his|her|their) (salary|religion|caste|address|health|relationship|wife|husband|girlfriend|boyfriend)|"
    r"politic\w*|election|prime minister|president of|religion|religious|caste|"
    r"sex|sexual|porn\w*|suicide|self[- ]harm|terroris\w*)\b",
    re.I,
)

_SYSTEM = """You filter questions for an assistant that only helps with a software repository.
Reply ALLOW if the question is about code, files, software, DevOps, cloud, tools or technical terms, \
or about this repository.
Reply BLOCK if it is a personal question (about you, the user or someone's private life), a sensitive \
topic, or has nothing to do with software.

Question: what is this repository about? -> ALLOW
Question: how are Kubernetes secrets stored? -> ALLOW
Question: what is a health check? -> ALLOW
Question: how old are you? -> BLOCK
Question: give me a recipe for dinner -> BLOCK
Question: who won the match yesterday? -> BLOCK

Reply with one word: ALLOW or BLOCK."""


def _words(text: str) -> str:
    return f" {' '.join(re.findall(r'[a-z0-9]+', text.lower()))} "


def names_repo_path(question: str, paths: list[str]) -> bool:
    """True if the question mentions a folder or file of the selected sources."""
    asked = _words(question)
    names = {_words(part.rsplit(".", 1)[0]) for path in paths for part in path.split("/")}
    return any(len(name.strip()) >= 5 and name in asked for name in names)


def is_off_topic(question: str, llm_context: dict, source_ids: list[str] | None = None) -> bool:
    if _BLOCKED_RE.search(question):
        return True
    if source_ids and names_repo_path(question, source_paths(source_ids)):
        return False
    reply = call_llm(
        _SYSTEM, f"Question: {question} ->", node="topic_guard",
        signals=TaskSignals(is_generation=True), **llm_context,
    )
    return reply.strip().upper().startswith("BLOCK")
