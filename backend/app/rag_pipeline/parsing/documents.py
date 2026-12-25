import io
import re
from functools import lru_cache

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.io import DocumentStream

from app.guardrails import secrets
from app.privacy import pii_masker
from app.rag_pipeline.chunking.types import Chunk
from app.rag_pipeline.multimodal.captioner import caption_image
from app.rag_pipeline.multimodal.ocr import extract_text as ocr_extract_text
from app.rag_pipeline.multimodal.tables import table_to_markdown
from app.rag_pipeline.parsing.markdown import chunk_markdown


def _sanitize(text: str) -> str:
    """Same secret-redaction + PII-masking guarantee chunking/dispatcher.py
    gives text files (§6.1, §19) - needed here explicitly because PDF/DOCX
    bytes never pass through that dispatcher (it only accepts str content)."""
    redacted, _ = secrets.redact(text)
    return pii_masker.mask(redacted)

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")

TARGET_WORDS = 300  # ~400 tokens per §6.2
OVERLAP_WORDS = 45  # ~15%


def chunk_plain_text(path: str, content: str, repo: str) -> list[Chunk]:
    """Recursive sentence-based splitting, per §6.2. Line numbers are
    approximate (plain text has no structural anchor finer than the file)."""
    sentences = [s for s in _SENTENCE_RE.split(content.strip()) if s.strip()]
    if not sentences:
        return []

    chunks: list[Chunk] = []
    current: list[str] = []
    current_words = 0
    start_sentence_idx = 0

    def flush(end_idx: int) -> None:
        if not current:
            return
        text = " ".join(current)
        chunks.append(
            Chunk(
                text=text,
                path=path,
                content_type="text",
                start_line=start_sentence_idx,  # sentence index, not a true line number
                end_line=end_idx,
                header=f"{repo} / {path}",
            )
        )

    for i, sentence in enumerate(sentences):
        word_count = len(sentence.split())
        current.append(sentence)
        current_words += word_count

        if current_words >= TARGET_WORDS:
            flush(i)
            # Carry the tail of this chunk into the next one, for overlap.
            overlap: list[str] = []
            overlap_words = 0
            for s in reversed(current):
                overlap_words += len(s.split())
                overlap.insert(0, s)
                if overlap_words >= OVERLAP_WORDS:
                    break
            current = overlap
            current_words = overlap_words
            start_sentence_idx = max(i - len(overlap) + 1, 0)

    flush(len(sentences) - 1)
    return chunks


@lru_cache
def _converter() -> DocumentConverter:
    opts = PdfPipelineOptions()
    opts.generate_picture_images = True  # otherwise PictureItem.get_image() returns None
    opts.images_scale = 2.0
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def parse_pdf_or_docx(path: str, content: bytes, repo: str) -> list[Chunk]:
    """§18's multimodal table: text via layout-aware parsing (Docling),
    tables kept whole (multimodal/tables.py), images OCR'd + captioned
    (multimodal/ocr.py, multimodal/captioner.py). `content_type` doubles as
    the §18 "modality" field - "markdown" for body text, "table", "image".

    Known overlap (documented, not accidental): the body-text chunks come
    from the whole document's markdown export, which already shows tables
    inline and an image placeholder where each appears - so a table/image's
    content exists both in its own tagged chunk *and* loosely in the
    surrounding text chunk's context. Precisely deduplicating that would
    need reconstructing the document from doc.texts item-by-item instead of
    using export_to_markdown() wholesale; the overlap is a reasonable
    tradeoff for keeping this simple, not an oversight."""
    result = _converter().convert(DocumentStream(name=path, stream=io.BytesIO(content)))
    doc = result.document

    chunks: list[Chunk] = chunk_markdown(path, _sanitize(doc.export_to_markdown()), repo)
    for c in chunks:
        c.content_type = "markdown"

    for i, table in enumerate(doc.tables):
        text = _sanitize(table_to_markdown(table, doc))
        if not text.strip():
            continue
        page = table.prov[0].page_no if table.prov else None
        chunks.append(
            Chunk(
                text=text,
                path=path,
                content_type="table",
                start_line=page or 0,
                end_line=page or 0,
                symbol=f"table_{i + 1}",
                header=f"{repo} / {path} / table {i + 1}",
                metadata={"page": page},
            )
        )

    for i, picture in enumerate(doc.pictures):
        image = picture.get_image(doc)
        if image is None:
            continue
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        image_bytes = buf.getvalue()

        caption = _sanitize(caption_image(image_bytes))
        ocr_text = _sanitize(ocr_extract_text(image_bytes))
        text = f"{caption}\n\nText visible in the image:\n{ocr_text}" if ocr_text.strip() else caption

        page = picture.prov[0].page_no if picture.prov else None
        chunks.append(
            Chunk(
                text=text,
                path=path,
                content_type="image",
                start_line=page or 0,
                end_line=page or 0,
                symbol=f"figure_{i + 1}",
                header=f"{repo} / {path} / figure {i + 1}",
                metadata={"page": page, "caption_is_model_output": True},
            )
        )

    return chunks
