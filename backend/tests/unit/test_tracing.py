import logging

import pytest
from langgraph.errors import GraphInterrupt

from app.agent.tracing import trace_node


def test_trace_node_logs_start_and_end(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="agent.trace"):
        with trace_node("trace-1", "some_node"):
            pass
    messages = [r.message for r in caplog.records]
    assert "node_start" in messages
    assert "node_end" in messages
    assert "node_error" not in messages


def test_trace_node_treats_interrupt_as_non_error(caplog) -> None:
    """A GraphInterrupt is how LangGraph's interrupt() implements a normal
    HITL pause, not a node failure - it must surface as "node_interrupted",
    not "node_error" (see tracing.py's docstring: without this, every
    human-approval gate pause logged a full traceback)."""
    with caplog.at_level(logging.INFO, logger="agent.trace"):
        with pytest.raises(GraphInterrupt):
            with trace_node("trace-1", "gate_node"):
                raise GraphInterrupt(("paused",))
    messages = [r.message for r in caplog.records]
    assert "node_interrupted" in messages
    assert "node_error" not in messages


def test_trace_node_logs_real_errors_as_errors(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="agent.trace"):
        with pytest.raises(ValueError):
            with trace_node("trace-1", "broken_node"):
                raise ValueError("boom")
    messages = [r.message for r in caplog.records]
    assert "node_error" in messages
