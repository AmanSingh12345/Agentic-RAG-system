import logging

from tree_sitter_language_pack import detect_language_from_path

from app.guardrails import secrets
from app.privacy import pii_masker
from app.rag_pipeline.chunking.sizing import fit_chunks
from app.rag_pipeline.chunking.types import Chunk
from app.rag_pipeline.parsing.code import chunk_code
from app.rag_pipeline.parsing.config import chunk_json, chunk_terraform, chunk_yaml
from app.rag_pipeline.parsing.documents import chunk_plain_text
from app.rag_pipeline.parsing.markdown import chunk_markdown

logger = logging.getLogger(__name__)

_CONFIG_EXTENSIONS = {".yaml": "yaml", ".yml": "yaml", ".json": "json", ".tf": "terraform"}
_TEXT_EXTENSIONS = {".txt", ".text"}
_MARKDOWN_EXTENSIONS = {".md", ".markdown"}


def _content_type_for(path: str) -> str:
    lower = path.lower()
    for ext in _MARKDOWN_EXTENSIONS:
        if lower.endswith(ext):
            return "markdown"
    for ext in _CONFIG_EXTENSIONS:
        if lower.endswith(ext):
            return "config"
    for ext in _TEXT_EXTENSIONS:
        if lower.endswith(ext):
            return "text"
    return "code"


def chunk_file(path: str, content: str, repo: str) -> list[Chunk]:
    return fit_chunks(_chunk_by_type(path, content, repo))


def _chunk_by_type(path: str, content: str, repo: str) -> list[Chunk]:
    """Secret-scans and PII-masks the whole file first (both are inline,
    newline-preserving replacements, so line numbers used by chunking below
    stay accurate), then dispatches to the content-type-specific chunker.
    Per AGENTIC_RAG_DESIGN.md §6.1 and §19: this must run before embedding,
    not after."""
    redacted, secret_hits = secrets.redact(content)
    if secret_hits:
        logger.warning("secrets redacted in %s: %s", path, [h.kind for h in secret_hits])

    content_type = _content_type_for(path)
    masked = pii_masker.mask(redacted, keep_heading_names=content_type == "markdown")
    lower = path.lower()

    if content_type == "markdown":
        return chunk_markdown(path, masked, repo)
    if content_type == "text":
        return chunk_plain_text(path, masked, repo)
    if content_type == "config":
        if lower.endswith(".tf"):
            return chunk_terraform(path, masked, repo)
        if lower.endswith(".json"):
            return chunk_json(path, masked, repo)
        return chunk_yaml(path, masked, repo)

    # Everything else: try code chunking via tree-sitter; fall back to plain
    # text if the language can't be detected at all.
    language = detect_language_from_path(path)
    if language is None:
        return chunk_plain_text(path, masked, repo)
    return chunk_code(path, masked, language, repo)
