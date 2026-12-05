"""Makes degraded copies of training invoices in data/degraded/, like the test set looks.

    uv run python -m evaluation.degrade --split dev [--limit 50] [--seed 7]

Each page is rendered, then rotated (a quarter turn or a half turn, plus a small skew), stained,
struck through, blurred and JPEG-compressed. The same id and seed give the same copy.

--mild writes data/mild/ instead: upright pages like the real train and test pages (no quarter or half turn),
a skew of up to 2.5 degrees, rendered at 100 dpi, one light stain, light blur and JPEG compression.
"""

import argparse
import io
import random
import time
import zlib

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter

from .common import invoice_pdf, split_ids


def degrade_page(page: Image.Image, rng: random.Random) -> Image.Image:
    page = page.convert("RGB")
    width, height = page.size

    stains = Image.new("RGBA", page.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(stains)
    for _ in range(rng.randint(1, 3)):
        x, y = rng.randint(0, width), rng.randint(0, height)
        radius = rng.randint(width // 12, width // 5)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(150, 100, 40, 70))
    page = Image.alpha_composite(page.convert("RGBA"), stains).convert("RGB")

    draw = ImageDraw.Draw(page)
    y1, y2 = rng.randint(0, height), rng.randint(0, height)
    draw.line((0, y1, width, y2), fill=(20, 20, 20), width=max(2, width // 300))

    angle = rng.choice([0, 90, 180, 270]) + rng.uniform(-4, 4)
    page = page.rotate(angle, expand=True, fillcolor=(255, 255, 255))
    page = page.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.2)))

    buffer = io.BytesIO()
    page.save(buffer, "JPEG", quality=rng.randint(35, 70))
    return Image.open(io.BytesIO(buffer.getvalue()))


def mild_page(page: Image.Image, rng: random.Random) -> Image.Image:
    page = page.convert("RGB")
    width, height = page.size
    stain = Image.new("RGBA", page.size, (0, 0, 0, 0))
    x, y, radius = rng.randint(0, width), rng.randint(0, height), rng.randint(width // 12, width // 6)
    ImageDraw.Draw(stain).ellipse((x - radius, y - radius, x + radius, y + radius), fill=(150, 100, 40, 45))
    page = Image.alpha_composite(page.convert("RGBA"), stain).convert("RGB")
    page = page.rotate(rng.uniform(-2.5, 2.5), expand=True, fillcolor=(255, 255, 255), resample=Image.BICUBIC)
    page = page.filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 0.7)))
    buffer = io.BytesIO()
    page.save(buffer, "JPEG", quality=rng.randint(50, 80))
    return Image.open(io.BytesIO(buffer.getvalue()))


def degrade(invoice_id: str, seed: int, dpi: int = 150, mild: bool = False) -> None:
    rng = random.Random(seed * 1_000_003 + zlib.crc32(invoice_id.encode()))
    pdf = pdfium.PdfDocument(invoice_pdf(invoice_id))
    dpi = 100 if mild else dpi
    pages = [(mild_page if mild else degrade_page)(page.render(scale=dpi / 72).to_pil(), rng) for page in pdf]
    target = invoice_pdf(invoice_id, degraded=True)
    if mild:
        target = target.parent.parent / "mild" / target.name
    target.parent.mkdir(parents=True, exist_ok=True)
    fixed = time.gmtime(
        1_767_225_600
    )  # 2026-01-01; PIL stamps the current time otherwise, changing the file hash
    pages[0].save(
        target,
        "PDF",
        resolution=dpi,
        save_all=True,
        append_images=pages[1:],
        creationDate=fixed,
        modDate=fixed,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", default="dev", choices=["dev", "holdout", "all"])
    parser.add_argument("--limit", type=int, default=0, help="0 means every invoice of the split")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--mild", action="store_true", help="upright, slightly skewed, 100 dpi copies in data/mild/")
    arguments = parser.parse_args()

    ids = sorted(split_ids(arguments.split))
    ids = ids[: arguments.limit] if arguments.limit else ids
    for invoice_id in ids:
        degrade(invoice_id, arguments.seed, mild=arguments.mild)
    folder = invoice_pdf("x", degraded=True).parent
    print(f"Degraded {len(ids)} invoices into {folder.parent / 'mild' if arguments.mild else folder}.")


if __name__ == "__main__":
    main()
