import random
import shutil
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

random.seed(7)

pdf_dir = Path("evals/invoices")
out_dir = Path("evals/dataset")
out_dir.mkdir(parents=True, exist_ok=True)


def render_page(pdf_path, zoom=2):
    """Turn the first page of a PDF into a Pillow image."""
    page = fitz.open(pdf_path)[0]
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def make_scan(img):
    """Flatbed scanner look: slight tilt, soft focus, grain."""
    img = img.rotate(random.uniform(-1.5, 1.5), expand=True,
                     fillcolor="white", resample=Image.BICUBIC)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    noise = Image.effect_noise(img.size, 25).convert("RGB")
    img = Image.blend(img, noise, 0.05)
    img = ImageEnhance.Contrast(img).enhance(random.uniform(0.9, 1.1))
    return img, 70  # image, JPEG quality


def make_photo(img):
    """Phone photo look: bigger tilt, uneven lighting, lower resolution."""
    img = img.rotate(random.uniform(-6, 6), expand=True,
                     fillcolor=(200, 200, 200), resample=Image.BICUBIC)
    # lighting gradient: one side of the page is darker
    gradient = Image.linear_gradient("L").rotate(90, expand=True)
    gradient = gradient.resize(img.size).point(lambda p: 150 + p * 105 // 255)
    img = ImageChops.multiply(img, gradient.convert("RGB"))
    img = ImageEnhance.Brightness(img).enhance(random.uniform(0.85, 1.0))
    img = img.filter(ImageFilter.GaussianBlur(1.0))
    new_size = (int(img.width * 0.75), int(img.height * 0.75))
    img = img.resize(new_size, Image.LANCZOS)
    return img, 55


for n in range(1, 31):
    name = f"invoice_{n:03d}"
    pdf_path = pdf_dir / f"{name}.pdf"

    if n <= 10:                      # 1-10: clean digital PDFs
        shutil.copy(pdf_path, out_dir / f"{name}.pdf")
    elif n <= 20:                    # 11-20: scans
        img, quality = make_scan(render_page(pdf_path))
        img.save(out_dir / f"{name}.jpg", "JPEG", quality=quality)
    else:                            # 21-30: phone photos
        img, quality = make_photo(render_page(pdf_path))
        img.save(out_dir / f"{name}.jpg", "JPEG", quality=quality)

print("done: 30 files in evals/dataset")