from tree_sitter_language_pack import LanguageNotFoundError, ParseFailedError, process
from tree_sitter_language_pack.options import ProcessConfig, ProcessResult, StructureItem

from app.rag_pipeline.chunking.types import Chunk

MAX_CHUNK_LINES = 60  # ~500 tokens per §6.2, approximated as lines of code


def _flatten(items: list[StructureItem]) -> list[StructureItem]:
    """One StructureItem per function, class or method - §6.2's granularity.
    A class also keeps its own chunk (signature + any class-level body) in
    addition to its methods."""
    flat: list[StructureItem] = []
    for item in items:
        flat.append(item)
        if item.children:
            flat.extend(_flatten(item.children))
    return flat


def _split_large_block(text: str, start_line: int) -> list[tuple[str, int, int]]:
    """Splits an oversized function/class body at blank-line block
    boundaries, closest approximation to "block boundaries" without a full
    indentation-aware splitter."""
    lines = text.splitlines()
    if len(lines) <= MAX_CHUNK_LINES:
        return [(text, start_line, start_line + len(lines) - 1)]

    pieces: list[tuple[str, int, int]] = []
    buf: list[str] = []
    buf_start = start_line
    for i, line in enumerate(lines):
        buf.append(line)
        at_blank_boundary = line.strip() == ""
        if (len(buf) >= MAX_CHUNK_LINES and at_blank_boundary) or i == len(lines) - 1:
            pieces.append(("\n".join(buf), buf_start, buf_start + len(buf) - 1))
            buf_start += len(buf)
            buf = []
    return pieces or [(text, start_line, start_line + len(lines) - 1)]


def chunk_code(path: str, content: str, language: str, repo: str) -> list[Chunk]:
    try:
        result: ProcessResult = process(content, ProcessConfig(language=language))
    except (LanguageNotFoundError, ParseFailedError):
        return _whole_file_fallback(path, content, language, repo)

    structure_items = _flatten(result.structure)
    if not structure_items:
        return _whole_file_fallback(path, content, language, repo)

    lines = content.splitlines()
    chunks: list[Chunk] = []

    for item in structure_items:
        start = item.span.start_line + 1  # tree-sitter spans are 0-indexed
        end = item.span.end_line + 1
        text = "\n".join(lines[start - 1 : end])
        if not text.strip():
            continue

        symbol = item.name or item.kind.name
        header = f"{repo} / {path} / {symbol}"

        for piece_text, piece_start, piece_end in _split_large_block(text, start):
            chunks.append(
                Chunk(
                    text=piece_text,
                    path=path,
                    content_type="code",
                    start_line=piece_start,
                    end_line=piece_end,
                    language=language,
                    symbol=symbol,
                    header=header,
                )
            )

    return chunks


def _whole_file_fallback(path: str, content: str, language: str, repo: str) -> list[Chunk]:
    """Used when tree-sitter can't parse the file (unsupported grammar,
    syntax error) or it has no top-level functions/classes - still indexed,
    just without symbol-level granularity."""
    header = f"{repo} / {path}"
    pieces = _split_large_block(content, 1)
    return [
        Chunk(
            text=text,
            path=path,
            content_type="code",
            start_line=start,
            end_line=end,
            language=language,
            header=header,
        )
        for text, start, end in pieces
    ]
