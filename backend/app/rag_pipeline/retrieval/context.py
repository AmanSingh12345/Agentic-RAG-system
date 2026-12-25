from app.rag_pipeline.retrieval.hybrid import RetrievedChunk

TOKEN_BUDGET_CHARS = 6000  # rough chars-per-token proxy (~1,500 tokens)


def assemble_context(chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """De-duplicates by point id and fits a token budget.

    NOTE: this does not yet do real parent-child expansion (§6.2's "search
    small child chunks, then hand the LLM the parent section up to ~1,500
    tokens") - that needs the chunker to emit linked parent sections
    alongside children, which isn't built. For now each retrieved chunk
    already is a whole function/class/section, so this is a reasonable
    stand-in, not a silent gap - documented here rather than left
    unexplained.
    """
    seen: set[str] = set()
    deduped: list[RetrievedChunk] = []
    for chunk in chunks:
        if chunk.id in seen:
            continue
        seen.add(chunk.id)
        deduped.append(chunk)

    fitted: list[RetrievedChunk] = []
    used_chars = 0
    for chunk in deduped:
        text = chunk.payload.get("text", "")
        if used_chars + len(text) > TOKEN_BUDGET_CHARS and fitted:
            continue  # too big for what is left; a later, smaller chunk may still fit
        fitted.append(chunk)
        used_chars += len(text)
    return fitted
