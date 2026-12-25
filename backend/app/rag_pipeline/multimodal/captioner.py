import base64

import httpx

from app.core.config import get_settings

VISION_MODEL = "moondream"

# moondream is picky about prompt phrasing: a longer, more instructive
# prompt ("...in 2-3 sentences, focusing on...") reproducibly made it emit
# an immediate stop token (empty response, eval_count=1) - verified directly
# against the Ollama API, not a bug in this module's plumbing. This shorter
# phrasing was tested and reliably returns a real caption that includes
# visible text.
_PROMPT = "Describe this image, including any visible text."


def caption_image(image_bytes: bytes) -> str:
    """§18: "a caption from a local vision model (for example qwen2.5vl on
    Ollama)." moondream is used here instead - much smaller (~1.6GB vs
    qwen2.5vl's multi-GB), same local/no-API-key property, better fit for
    the "light profile" this build uses everywhere else (see
    rag_pipeline/embedding/embedder.py)."""
    settings = get_settings()
    encoded = base64.b64encode(image_bytes).decode("ascii")

    resp = httpx.post(
        f"{settings.ollama_base_url}/api/chat",
        json={
            "model": VISION_MODEL,
            "messages": [{"role": "user", "content": _PROMPT, "images": [encoded]}],
            "stream": False,
        },
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["message"]["content"].strip()
