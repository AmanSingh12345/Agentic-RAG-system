from app.agent.state import AgentState, Evidence
from app.rag_pipeline.pipeline import retrieve as retrieve_chunks


def retrieve(state: AgentState) -> AgentState:
    query = state.get("rewritten_query") or state["question"]
    chunks = retrieve_chunks(
        query=query,
        source_ids=state["source_ids"],
        allowed_roles=state["allowed_roles"],
    )

    evidence: list[Evidence] = [
        Evidence(
            id=f"E{i + 1}",
            type="KB",
            content_type=c.get("content_type", "text"),
            path=c["path"],
            repo=c["repo"],
            commit_sha=c.get("commit_sha"),
            start_line=c["start_line"],
            end_line=c["end_line"],
            url=None,
            text=c["text"],
            score=c["score"],
        )
        for i, c in enumerate(chunks)
    ]
    return {**state, "evidence": evidence}
