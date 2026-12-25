from dataclasses import dataclass, field


@dataclass
class Chunk:
    """A unit of retrievable text, before embedding/indexing fill in the
    remaining AGENTIC_RAG_DESIGN.md §6.3 metadata fields (content_hash,
    embed_model, indexed_at, parent_id)."""

    text: str
    path: str
    content_type: str  # "code" | "markdown" | "config" | "text"
    start_line: int
    end_line: int
    language: str | None = None
    symbol: str | None = None  # function/class/heading name, if any
    header: str = ""  # contextual prefix: "repo / path / symbol" (§6.2.2)
    is_parent: bool = False  # True for the larger section a child expands to
    parent_key: str | None = None  # groups children under the same parent
    metadata: dict = field(default_factory=dict)

    @property
    def embedding_text(self) -> str:
        """What actually gets embedded: contextual header + content, per
        §6.2's "Contextual header" technique."""
        if self.header:
            return f"{self.header}\n\n{self.text}"
        return self.text
