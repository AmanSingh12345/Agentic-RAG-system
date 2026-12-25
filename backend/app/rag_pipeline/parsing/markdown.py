import re

from app.rag_pipeline.chunking.types import Chunk

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE_RE = re.compile(r"^(```|~~~)")

TARGET_CHUNK_LINES = 50  # ~400 tokens per §6.2, approximated as lines


def _split_into_sections(lines: list[str]) -> list[tuple[str, int, list[str]]]:
    """Splits on heading lines, but never inside a fenced code block - a
    '#' that starts a line inside a fence is just a shell comment or similar,
    not a heading."""
    sections: list[tuple[str, int, list[str]]] = []
    current_heading = ""
    current_start = 1
    current_lines: list[str] = []
    in_fence = False

    def flush(end_line: int) -> None:
        if current_lines:
            sections.append((current_heading, current_start, list(current_lines)))

    for i, line in enumerate(lines, start=1):
        if _FENCE_RE.match(line.strip()):
            in_fence = not in_fence
            current_lines.append(line)
            continue

        match = _HEADING_RE.match(line) if not in_fence else None
        if match:
            flush(i - 1)
            current_heading = match.group(2).strip()
            current_start = i
            current_lines = [line]
        else:
            current_lines.append(line)

    flush(len(lines))
    return sections


def _split_oversized_section(
    heading: str, start_line: int, lines: list[str]
) -> list[tuple[str, int, int]]:
    if len(lines) <= TARGET_CHUNK_LINES:
        return [("\n".join(lines), start_line, start_line + len(lines) - 1)]

    pieces: list[tuple[str, int, int]] = []
    buf: list[str] = []
    buf_start = start_line
    in_fence = False
    in_table = False

    for i, line in enumerate(lines):
        if _FENCE_RE.match(line.strip()):
            in_fence = not in_fence
        in_table = line.strip().startswith("|")
        buf.append(line)

        at_safe_boundary = (not in_fence) and (not in_table) and line.strip() == ""
        if len(buf) >= TARGET_CHUNK_LINES and at_safe_boundary:
            pieces.append(("\n".join(buf), buf_start, buf_start + len(buf) - 1))
            buf_start += len(buf)
            buf = []

    if buf:
        pieces.append(("\n".join(buf), buf_start, buf_start + len(buf) - 1))
    return pieces


def chunk_markdown(path: str, content: str, repo: str) -> list[Chunk]:
    lines = content.splitlines()
    sections = _split_into_sections(lines)

    chunks: list[Chunk] = []
    for heading, start, section_lines in sections:
        if not any(l.strip() for l in section_lines):
            continue
        header = f"{repo} / {path} / {heading}" if heading else f"{repo} / {path}"
        for text, piece_start, piece_end in _split_oversized_section(heading, start, section_lines):
            chunks.append(
                Chunk(
                    text=text,
                    path=path,
                    content_type="markdown",
                    start_line=piece_start,
                    end_line=piece_end,
                    symbol=heading or None,
                    header=header,
                )
            )
    return chunks
