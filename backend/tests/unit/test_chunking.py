from app.rag_pipeline.chunking.dispatcher import chunk_file
from app.rag_pipeline.parsing.code import chunk_code
from app.rag_pipeline.parsing.markdown import chunk_markdown


def test_code_chunking_splits_by_function_and_method() -> None:
    src = (
        "def foo(x):\n"
        "    return x + 1\n"
        "\n"
        "\n"
        "class Bar:\n"
        "    def baz(self):\n"
        "        return 1\n"
    )
    chunks = chunk_code("app.py", src, "python", "owner/repo")
    symbols = {c.symbol for c in chunks}
    assert symbols == {"foo", "Bar", "baz"}
    assert all(c.header.startswith("owner/repo / app.py") for c in chunks)


def test_markdown_chunking_does_not_split_inside_code_fence() -> None:
    md = "# Title\n\n## Section\n\n```python\n# not a heading\nx = 1\n```\n"
    chunks = chunk_markdown("README.md", md, "owner/repo")
    section = next(c for c in chunks if c.symbol == "Section")
    assert "# not a heading" in section.text


def test_dispatcher_redacts_secrets_before_chunking() -> None:
    content = 'token = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n'
    chunks = chunk_file("config.py", content, "owner/repo")
    combined = " ".join(c.text for c in chunks)
    assert "ghp_abcdefghijklmnopqrstuvwxyz0123456789" not in combined
    assert "REDACTED" in combined


def test_dispatcher_masks_pii_before_chunking() -> None:
    content = "Reach out to jane.doe@example.com for access.\n"
    chunks = chunk_file("notes.txt", content, "owner/repo")
    combined = " ".join(c.text for c in chunks)
    assert "jane.doe@example.com" not in combined
    assert "<EMAIL_1>" in combined
