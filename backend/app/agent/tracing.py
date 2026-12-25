"""§14: "One trace_id per question, covering every node, model call and
retrieved chunk." Langfuse (§3) is explicitly "optional" in the stack table
and would mean standing up another self-hosted service; this is the
non-optional baseline instead - structured logging keyed by trace_id, so
every node's entry/exit is correlatable without needing extra
infrastructure. Wiring an actual Langfuse exporter later means adding one
more sink in log_node_event(), not restructuring how nodes report."""

import logging
import time
from contextlib import contextmanager

from langgraph.errors import GraphInterrupt

logger = logging.getLogger("agent.trace")


@contextmanager
def trace_node(trace_id: str, node: str):
    """GraphInterrupt is deliberately not treated as an error here: it's how
    LangGraph's interrupt() implements a normal, expected pause for a HITL
    gate (web_search_gate, review_gate) - it works by raising, but it is
    control flow, not a failure. Verified directly: without this
    distinction, every single human-approval pause was logged as
    "node_error" with a full traceback, which would make a real trace
    unreadable (indistinguishable from actual node failures)."""
    start = time.perf_counter()
    logger.info("node_start", extra={"trace_id": trace_id, "node": node})
    try:
        yield
    except GraphInterrupt:
        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "node_interrupted", extra={"trace_id": trace_id, "node": node, "duration_ms": duration_ms}
        )
        raise
    except Exception:
        duration_ms = (time.perf_counter() - start) * 1000
        logger.exception(
            "node_error", extra={"trace_id": trace_id, "node": node, "duration_ms": duration_ms}
        )
        raise
    else:
        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "node_end", extra={"trace_id": trace_id, "node": node, "duration_ms": duration_ms}
        )
