from typing import Any

from langgraph.types import interrupt


def request_approval(kind: str, payload: dict[str, Any]) -> Any:
    """Thin, consistent wrapper over LangGraph's interrupt() (§11: "Implemented
    with LangGraph interrupt() and a review queue table"). `kind` tags which
    of the two mandatory gates this is - "web_search" (resumed by the asking
    user, same request flow) or "review" (resumed by a reviewer, via
    hitl/review_queue.py) - so callers inspecting the raised interrupt value
    downstream (e.g. the chat API) know which one fired."""
    return interrupt({"kind": kind, **payload})
