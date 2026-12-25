import logging
import re

from app.agent.state import AgentState, Evidence
from app.guardrails.input import check_injection
from app.rag_pipeline.chunking.sizing import split_text
from app.rag_pipeline.corrective.grader import sigmoid
from app.rag_pipeline.retrieval.rerank import score_texts
from app.websearch.fetch import fetch_many
from app.websearch.searxng import search

logger = logging.getLogger(__name__)
_URL_RE = re.compile(r"https?://\S+")
WEB_USEFUL_THRESHOLD = 0.50  # normalized (sigmoid) cross-encoder score


def _best_passage(query: str, page: str) -> str:
    passages = [p for p, _ in split_text(page[:30_000], 1200)]
    if not passages:
        return ""
    scores = score_texts(query, passages)
    return passages[scores.index(max(scores))]


def web_search_node(state: AgentState) -> AgentState:
    query = state.get("rewritten_query") or state["question"]
    # Links the user put in the question are read first.
    linked = [u.rstrip(".,;:!?)]}>'\"") for u in _URL_RE.findall(state["question"])]
    try:
        results = search(_URL_RE.sub("", query).strip() or query, max_results=5)
    except Exception as exc:  # noqa: BLE001 - search being down must not fail the answer
        logger.warning("web search failed: %s", exc)
        results = []

    targets = [(u, u, "") for u in linked] + [(r.url, r.title, r.snippet) for r in results if r.url not in linked]
    pages = fetch_many([url for url, _, _ in targets])

    web_evidence: list[Evidence] = []
    for (url, title, snippet), page in zip(targets, pages):
        body = _best_passage(query, page) or snippet
        if not body or check_injection(body):
            continue
        web_evidence.append(Evidence(
            id=f"W{len(web_evidence) + 1}", type="WEB", content_type="web", path=url, repo=None,
            commit_sha=None, start_line=None, end_line=None, url=url, text=f"{title}\n{body}", score=0.0,
        ))
    return {**state, "web_results": web_evidence}


def grade_web_node(state: AgentState) -> AgentState:
    """§2.2's "Grade web results" - useful vs weak, by the same
    cross-encoder used for KB grading (consistent scoring across both
    evidence sources)."""
    web_results = state["web_results"]
    if not web_results:
        return {**state, "web_grade": "weak"}

    query = state.get("rewritten_query") or state["question"]
    scores = score_texts(query, [w["text"] for w in web_results])
    scored_results = [{**w, "score": s} for w, s in zip(web_results, scores)]

    best = max(sigmoid(s) for s in scores)
    return {
        **state,
        "web_results": sorted(scored_results, key=lambda w: w["score"], reverse=True)[:3],
        "web_grade": "useful" if best >= WEB_USEFUL_THRESHOLD else "weak",
    }
