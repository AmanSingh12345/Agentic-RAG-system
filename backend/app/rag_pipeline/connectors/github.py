import io
import os
import re
import tarfile
from dataclasses import dataclass

import httpx

# Only ever used to build our own URLs below - the caller supplies owner/repo/
# ref, never a raw URL, so there is no SSRF surface here (AGENTIC_RAG_DESIGN.md
# §6.1, §20: read-only, no `git push` path, fetch a snapshot archive over
# HTTPS into a temporary folder).
_GITHUB_API = "https://api.github.com"
_CODELOAD = "https://codeload.github.com"

_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")

MAX_TARBALL_BYTES = 200 * 1024 * 1024  # 200 MB
MAX_FILE_BYTES = 1 * 1024 * 1024  # 1 MB per file

_SKIP_DIR_NAMES = {
    ".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv",
    "vendor", "target", ".next", ".turbo",
}
_SKIP_SUFFIXES = {
    ".lock", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".zip", ".tar", ".gz", ".whl", ".so", ".dll", ".exe", ".bin", ".pdf",
    ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3", ".db", ".sqlite3",
}
_SKIP_EXACT_NAMES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "Cargo.lock", "go.sum",
}


class GithubConnectorError(Exception):
    pass


@dataclass
class FetchedFile:
    path: str  # relative path inside the repo
    content: str  # decoded as text; binary/undecodable files are skipped upstream


@dataclass
class RepoSnapshot:
    owner: str
    repo: str
    commit_sha: str
    files: list[FetchedFile]


def _validate_segment(value: str, field: str) -> str:
    if not value or not _NAME_RE.match(value):
        raise GithubConnectorError(f"invalid {field}: {value!r}")
    return value


def _should_skip(path: str, size: int) -> bool:
    if size > MAX_FILE_BYTES:
        return True
    parts = path.split("/")
    if any(p in _SKIP_DIR_NAMES for p in parts):
        return True
    name = parts[-1]
    if name in _SKIP_EXACT_NAMES:
        return True
    if any(name.endswith(suf) for suf in _SKIP_SUFFIXES):
        return True
    return False


def _resolve_commit_sha(owner: str, repo: str, ref: str, github_token: str | None) -> str:
    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    url = f"{_GITHUB_API}/repos/{owner}/{repo}/commits/{ref}"
    resp = httpx.get(url, headers=headers, timeout=15)
    if resp.status_code != 200:
        raise GithubConnectorError(
            f"could not resolve ref {ref!r} for {owner}/{repo}: HTTP {resp.status_code}"
        )
    return resp.json()["sha"]


def fetch_repo_snapshot(
    owner: str, repo: str, ref: str = "HEAD", github_token: str | None = None
) -> RepoSnapshot:
    """Fetches a read-only tarball snapshot of a GitHub repo at a pinned
    commit SHA - no `git clone`, no working copy that could be pushed to.
    Files are filtered (binaries, locks, build output, oversized) before
    ever being returned, so nothing downstream has to re-filter."""
    owner = _validate_segment(owner, "owner")
    repo = _validate_segment(repo, "repo")

    commit_sha = _resolve_commit_sha(owner, repo, ref, github_token)

    tarball_url = f"{_CODELOAD}/{owner}/{repo}/tar.gz/{commit_sha}"
    headers = {}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    with httpx.stream("GET", tarball_url, headers=headers, timeout=60, follow_redirects=True) as resp:
        if resp.status_code != 200:
            raise GithubConnectorError(f"tarball download failed: HTTP {resp.status_code}")

        buf = io.BytesIO()
        total = 0
        for chunk in resp.iter_bytes():
            total += len(chunk)
            if total > MAX_TARBALL_BYTES:
                raise GithubConnectorError(f"tarball exceeds {MAX_TARBALL_BYTES} bytes, aborting")
            buf.write(chunk)
        buf.seek(0)

    files: list[FetchedFile] = []
    with tarfile.open(fileobj=buf, mode="r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            # tarball root is "<repo>-<sha>/...": strip that prefix.
            rel_path = member.name.split("/", 1)[1] if "/" in member.name else member.name
            if not rel_path or _should_skip(rel_path, member.size):
                continue
            # Defence in depth against path traversal, even though we only
            # read into memory here and never extract to disk.
            if os.path.isabs(rel_path) or ".." in rel_path.split("/"):
                continue

            extracted = tar.extractfile(member)
            if extracted is None:
                continue
            raw = extracted.read()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue  # binary file that slipped past the suffix filter

            files.append(FetchedFile(path=rel_path, content=text))

    return RepoSnapshot(owner=owner, repo=repo, commit_sha=commit_sha, files=files)
