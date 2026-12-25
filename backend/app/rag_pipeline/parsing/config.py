import json
import re

import yaml

from app.rag_pipeline.chunking.types import Chunk

_TF_BLOCK_RE = re.compile(
    r'^(resource|module|variable|output|data|provider|terraform)\b.*\{', re.MULTILINE
)


def _tf_blocks(content: str) -> list[tuple[str, int, int]]:
    """Splits a Terraform file into its top-level blocks by brace matching."""
    lines = content.splitlines()
    blocks: list[tuple[str, int, int]] = []
    i = 0
    while i < len(lines):
        if _TF_BLOCK_RE.match(lines[i]):
            depth = lines[i].count("{") - lines[i].count("}")
            start = i
            j = i + 1
            while j < len(lines) and depth > 0:
                depth += lines[j].count("{") - lines[j].count("}")
                j += 1
            blocks.append(("\n".join(lines[start:j]), start + 1, j))
            i = j
        else:
            i += 1
    return blocks


def chunk_terraform(path: str, content: str, repo: str) -> list[Chunk]:
    blocks = _tf_blocks(content)
    if not blocks:
        return [Chunk(text=content, path=path, content_type="config", start_line=1,
                       end_line=len(content.splitlines()), language="terraform",
                       header=f"{repo} / {path}")]

    chunks = []
    for text, start, end in blocks:
        first_line = text.splitlines()[0].rstrip(" {")
        header = f"{repo} / {path} / {first_line}"
        chunks.append(
            Chunk(text=text, path=path, content_type="config", start_line=start,
                  end_line=end, language="terraform", symbol=first_line, header=header)
        )
    return chunks


def _manifest_chunks(path: str, content: str, repo: str) -> list[Chunk]:
    """Kubernetes-style YAML: one chunk per resource, labelled by kind and name."""
    lines = content.splitlines()
    bounds = [-1] + [i for i, line in enumerate(lines) if line.rstrip() == "---"] + [len(lines)]
    chunks = []
    for before, after in zip(bounds, bounds[1:]):
        text = "\n".join(lines[before + 1 : after])
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError:
            return []
        if not text.strip() or doc is None:
            continue
        if not isinstance(doc, dict) or "kind" not in doc:
            return []
        meta = doc.get("metadata")
        symbol = f"{doc['kind']} {meta.get('name', '') if isinstance(meta, dict) else ''}".strip()
        chunks.append(Chunk(text=text, path=path, content_type="config", start_line=before + 2,
                            end_line=after, language="yaml", symbol=symbol, header=f"{repo} / {path} / {symbol}"))
    return chunks


def chunk_yaml(path: str, content: str, repo: str) -> list[Chunk]:
    manifests = _manifest_chunks(path, content, repo)
    if manifests:
        return manifests
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError:
        data = None

    if not isinstance(data, dict) or not data:
        return [Chunk(text=content, path=path, content_type="config", start_line=1,
                       end_line=len(content.splitlines()), language="yaml",
                       header=f"{repo} / {path}")]

    lines = content.splitlines()
    top_level_starts = [
        i for i, line in enumerate(lines) if re.match(r"^[A-Za-z0-9_.\-]+:\s*.*$", line)
    ]
    chunks = []
    for idx, start in enumerate(top_level_starts):
        end = (top_level_starts[idx + 1] - 1) if idx + 1 < len(top_level_starts) else len(lines) - 1
        text = "\n".join(lines[start : end + 1])
        if not text.strip():
            continue
        key = lines[start].split(":", 1)[0].strip()
        chunks.append(
            Chunk(text=text, path=path, content_type="config", start_line=start + 1,
                  end_line=end + 1, language="yaml", symbol=key, header=f"{repo} / {path} / {key}")
        )
    return chunks or [Chunk(text=content, path=path, content_type="config", start_line=1,
                             end_line=len(lines), language="yaml", header=f"{repo} / {path}")]


def chunk_json(path: str, content: str, repo: str) -> list[Chunk]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        data = None

    if not isinstance(data, dict) or not data:
        return [Chunk(text=content, path=path, content_type="config", start_line=1,
                       end_line=len(content.splitlines()), language="json",
                       header=f"{repo} / {path}")]

    chunks = []
    for key, value in data.items():
        text = json.dumps({key: value}, indent=2)
        chunks.append(
            Chunk(text=text, path=path, content_type="config", start_line=1, end_line=1,
                  language="json", symbol=key, header=f"{repo} / {path} / {key}")
        )
    return chunks
