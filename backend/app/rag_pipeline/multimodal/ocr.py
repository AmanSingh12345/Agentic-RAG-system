import io
from functools import lru_cache

import easyocr
import numpy as np
from PIL import Image

# §18: OCR for scanned pages and images. The design doc suggests Tesseract;
# this environment couldn't grant the admin rights chocolatey needed to
# install it as a system binary, so EasyOCR (pip-installable, PyTorch-based,
# no system binary required) is used instead - see governance/model_registry.py.


@lru_cache
def _reader() -> easyocr.Reader:
    return easyocr.Reader(["en"], gpu=False)


def extract_text(image_bytes: bytes) -> str:
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    results = _reader().readtext(np.array(image), detail=0)
    return "\n".join(results)
