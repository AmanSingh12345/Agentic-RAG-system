from app.rag_pipeline.chunking.sizing import MAX_CHARS, fit_chunks, split_text
from app.rag_pipeline.chunking.types import Chunk
from app.websearch.fetch import is_public_url


def test_oversized_text_is_split_without_losing_words():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 80 for i in range(12))
    pieces = split_text(text)
    assert all(len(p) <= MAX_CHARS for p, _ in pieces)
    assert " ".join(p for p, _ in pieces).split() == text.split()
    lines = text.split("\n")
    assert all(lines[offset] == piece.split("\n")[0] or not lines[offset] for piece, offset in pieces)


def test_small_config_fragments_merge_but_code_does_not():
    def make(kind, n):
        return Chunk(text=f"k{n}: v", path="f", content_type=kind, start_line=n, end_line=n)

    assert len(fit_chunks([make("config", 1), make("config", 2)])) == 1
    assert len(fit_chunks([make("code", 1), make("code", 2)])) == 2


def test_internal_addresses_are_refused():
    for url in ("http://localhost/x", "http://127.0.0.1", "http://10.0.0.5", "http://169.254.169.254/",
                "file:///etc/passwd", "http://8.8.8.8:6379"):
        assert not is_public_url(url), url
    assert is_public_url("http://8.8.8.8/")


def test_citation_after_full_stop_stays_with_its_sentence():
    from app.scoring.claims import split_claims

    claims = split_claims("It uses argon2. [E1] Web pages agree [W2].")
    assert [c["evidence_ids"] for c in claims] == [["E1"], ["W2"]]


def test_questions_naming_a_repo_folder_are_on_topic():
    from app.guardrails.topic import names_repo_path

    paths = ["sock-shop/base/user-svc.yaml", "sync-waves/manifests.yaml"]
    assert names_repo_path("which services are in sock-shop?", paths)
    assert names_repo_path("what are sync waves?", paths)
    assert not names_repo_path("how old are you?", paths)
