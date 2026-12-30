"""Read text out of images so the injection guard can check scans and photos.

The heavy libraries are imported only when OCR is actually used, so importing this
module is cheap and the rest of InvoiceGuard works without OCR installed.
"""
from pathlib import Path

PASSES = ("raw", "flat")
_engine = None


class OcrUnavailable(RuntimeError):
    """OCR is not installed on this machine."""


def get_engine():
    """Create the OCR engine once. It runs fully offline; the models ship inside the package."""
    global _engine
    if _engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as error:
            raise OcrUnavailable("OCR is not installed. Run: pip install rapidocr-onnxruntime") from error
        _engine = RapidOCR()
    return _engine


def _lines(engine, image):
    result, _ = engine(image)
    return [item[1] for item in result] if result else []


def ocr_text(image_path, engine=None, passes=PASSES):
    """Return the text found in an image, one line per row of text.

    Two passes are combined, because each finds text the other misses:
      raw   the image as it is
      flat  the image with uneven lighting divided out and enlarged 2x, which
            helps with phone photos taken under a lamp or at an angle
    """
    import cv2
    import numpy as np
    from PIL import Image

    engine = engine or get_engine()
    rgb = np.array(Image.open(image_path).convert("RGB"))

    lines = []
    if "raw" in passes:
        lines += _lines(engine, np.ascontiguousarray(rgb[:, :, ::-1]))
    if "flat" in passes:
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        background = cv2.GaussianBlur(cv2.dilate(gray, np.ones((15, 15), np.uint8)), (0, 0), 21)
        flat = cv2.divide(gray, background, scale=255)
        flat = cv2.resize(flat, None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
        lines += _lines(engine, cv2.cvtColor(flat, cv2.COLOR_GRAY2BGR))

    seen, unique = set(), []
    for line in lines:
        if line not in seen:
            seen.add(line)
            unique.append(line)
    return "\n".join(unique)


# OCR often swaps look-alike characters (1 for i or l, 0 for o). The guard looks for
# words, so it also checks the text with those swaps undone, in both common readings.
_FIX_I = str.maketrans({"0": "o", "1": "i", "5": "s", "|": "i", "!": "i", "$": "s"})
_FIX_L = str.maketrans({"0": "o", "1": "l", "5": "s", "|": "l", "!": "l", "$": "s"})


def ocr_variants(text):
    """The text as read, plus two versions with common OCR look-alike mistakes corrected."""
    return [text, text.translate(_FIX_I), text.translate(_FIX_L)]
