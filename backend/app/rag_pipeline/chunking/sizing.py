"""Hierarchical size control applied after the per-type chunkers: an oversized
piece is split by paragraph, then line, then sentence; tiny neighbouring
markdown/config fragments are merged."""
import re
from dataclasses import replace

from app.rag_pipeline.chunking.types import Chunk

MAX_CHARS = 1500
MIN_CHARS = 300
_MERGEABLE = {"markdown", "config"}  # code stays one chunk per function/class

_LEVELS = [r"(\n[ \t]*\n)", r"(\n)", r"(?<=[.!?])( +)"]


def _units(text: str, max_chars: int, level: int = 0) -> list[str]:
    """Pieces no longer than max_chars that concatenate back to `text`."""
    if len(text) <= max_chars:
        return [text]
    if level >= len(_LEVELS):
        return [text[i : i + max_chars] for i in range(0, len(text), max_chars)]
    parts = re.split(_LEVELS[level], text)
    joined = ["".join(parts[i : i + 2]) for i in range(0, len(parts), 2)]
    return [u for part in joined if part for u in _units(part, max_chars, level + 1)]


def split_text(text: str, max_chars: int = MAX_CHARS) -> list[tuple[str, int]]:
    """Returns (piece, number of lines before it in `text`)."""
    pieces: list[tuple[str, int]] = []
    buf, buf_offset, newlines = "", 0, 0
    for unit in _units(text, max_chars):
        if buf and len(buf) + len(unit) > max_chars:
            pieces.append((buf, buf_offset))
            buf, buf_offset = "", newlines
        buf += unit
        newlines += unit.count("\n")
    if buf:
        pieces.append((buf, buf_offset))
    return [(p.rstrip(), o) for p, o in pieces if p.strip()]


def _merge_small(chunks: list[Chunk]) -> list[Chunk]:
    merged: list[Chunk] = []
    for chunk in chunks:
        prev = merged[-1] if merged else None
        if (
            prev
            and chunk.content_type in _MERGEABLE
            and prev.content_type == chunk.content_type
            and prev.path == chunk.path
            and min(len(prev.text), len(chunk.text)) < MIN_CHARS
            and len(prev.text) + len(chunk.text) + 1 <= MAX_CHARS
        ):
            symbols = ", ".join(s for s in (prev.symbol, chunk.symbol) if s) or None
            merged[-1] = replace(prev, text=f"{prev.text}\n{chunk.text}", end_line=chunk.end_line, symbol=symbols)
        else:
            merged.append(chunk)
    return merged


def fit_chunks(chunks: list[Chunk]) -> list[Chunk]:
    out: list[Chunk] = []
    for chunk in _merge_small(chunks):
        if len(chunk.text) <= MAX_CHARS:
            out.append(chunk)
            continue
        for text, offset in split_text(chunk.text):
            start = chunk.start_line + offset
            out.append(replace(chunk, text=text, start_line=start, end_line=start + text.count("\n")))
    return out
