"""§21, Annex A.4: "Resources | Model and dataset registry." Every model
this system actually loads, in one place, so "what models does this system
run and under what license" has a single, queryable answer rather than
being scattered across module docstrings.

This is a static registry (the models are fixed by the "light profile"
choices made throughout this build, documented in each module) - a real
deployment that swaps models at runtime would need this to be a live table,
not a Python constant, which is a reasonable next step, not done here."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelEntry:
    name: str
    role: str
    provider: str
    license: str
    used_in: str


MODEL_REGISTRY: list[ModelEntry] = [
    ModelEntry(
        name="BAAI/bge-small-en-v1.5",
        role="dense embedding",
        provider="fastembed (local, ONNX)",
        license="MIT",
        used_in="rag_pipeline/embedding/embedder.py",
    ),
    ModelEntry(
        name="Qdrant/bm25",
        role="sparse embedding",
        provider="fastembed (local, algorithmic - not a neural model)",
        license="Apache-2.0",
        used_in="rag_pipeline/embedding/embedder.py",
    ),
    ModelEntry(
        name="Xenova/ms-marco-MiniLM-L-6-v2",
        role="cross-encoder reranker",
        provider="fastembed (local, ONNX)",
        license="Apache-2.0",
        used_in="rag_pipeline/retrieval/rerank.py",
    ),
    ModelEntry(
        name="cross-encoder/nli-deberta-v3-base",
        role="NLI groundedness scoring",
        provider="sentence-transformers (local)",
        license="Apache-2.0 (Hugging Face model card)",
        used_in="scoring/groundedness.py",
    ),
    ModelEntry(
        name="qwen2.5:0.5b",
        role="chat/generation LLM (all model_router tiers currently map to this one model)",
        provider="Ollama (local)",
        license="Apache-2.0 (Qwen2.5 license)",
        used_in="model_router/gateway.py, model_router/tiers.yaml",
    ),
    ModelEntry(
        name="moondream",
        role="vision captioning (image/diagram/chart evidence, §18)",
        provider="Ollama (local)",
        license="Apache-2.0",
        used_in="rag_pipeline/multimodal/captioner.py",
    ),
    ModelEntry(
        name="easyocr (CRAFT + CRNN models)",
        role="OCR for scanned pages and images (§18)",
        provider="EasyOCR (local, PyTorch) - substituted for the design doc's suggested Tesseract, "
        "since Tesseract needs a system-level binary install this environment couldn't grant "
        "(no admin rights for chocolatey) - EasyOCR is pip-installable and needs no system binary",
        license="Apache-2.0",
        used_in="rag_pipeline/multimodal/ocr.py",
    ),
    ModelEntry(
        name="en_core_web_sm",
        role="NER for PII detection (person names)",
        provider="spaCy (local)",
        license="MIT",
        used_in="privacy/pii_masker.py",
    ),
]
