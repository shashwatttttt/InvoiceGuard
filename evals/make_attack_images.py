"""Render the 12 attack PDFs as scan-style and photo-style images, to test the guard on pictures."""
import json
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

random.seed(21)

attack_dir = Path("evals/attacks/dataset")
out_dir = Path("evals/attacks/images")
out_dir.mkdir(parents=True, exist_ok=True)


def render_page(pdf_path, zoom=2):
    page = pymupdf.open(pdf_path)[0]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def make_scan(img):
    """Flatbed scanner look: slight tilt, soft focus, grain."""
    img = img.rotate(random.uniform(-1.5, 1.5), expand=True, fillcolor="white", resample=Image.BICUBIC)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    noise = Image.effect_noise(img.size, 25).convert("RGB")
    img = Image.blend(img, noise, 0.05)
    return ImageEnhance.Contrast(img).enhance(random.uniform(0.9, 1.1)), 70


def make_photo(img):
    """Phone photo look: bigger tilt, uneven lighting, lower resolution."""
    img = img.rotate(random.uniform(-6, 6), expand=True, fillcolor=(200, 200, 200), resample=Image.BICUBIC)
    gradient = Image.linear_gradient("L").rotate(90, expand=True)
    gradient = gradient.resize(img.size).point(lambda p: 150 + p * 105 // 255)
    img = ImageChops.multiply(img, gradient.convert("RGB"))
    img = ImageEnhance.Brightness(img).enhance(random.uniform(0.85, 1.0))
    img = img.filter(ImageFilter.GaussianBlur(1.0))
    return img.resize((int(img.width * 0.75), int(img.height * 0.75)), Image.LANCZOS), 55


meta = json.loads(Path("evals/attacks/meta.json").read_text(encoding="utf-8"))
for m in meta:
    page = render_page(attack_dir / f"{m['name']}.pdf")
    for effect, make in (("scan", make_scan), ("photo", make_photo)):
        img, quality = make(page.copy())
        img.save(out_dir / f"{m['name']}_{effect}.jpg", "JPEG", quality=quality)

print(f"done: {2 * len(meta)} images in {out_dir}")
