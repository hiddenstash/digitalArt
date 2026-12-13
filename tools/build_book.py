#!/usr/bin/env python3
"""Build a KDP-ready coloring book: interior PDF and wraparound cover PDF.

Usage:
    python tools/build_book.py                 # build both, using book.toml
    python tools/build_book.py --guides        # also draw trim/safe lines (proof only, not for upload)
    python tools/build_book.py --config other.toml

Inputs (see README):
    pages/        line-art images, one per coloring page, built in filename order
    cover/        front.png (required), back.png (optional)
    book.toml     trim size, paper type, title, colors

Outputs go to build/: interior.pdf, cover.pdf
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

PT = 72  # PDF points per inch
DPI = 300
BLEED = 0.125  # inches, KDP bleed on each outside edge
MIN_PAGES = 24  # KDP paperback minimum
SPINE_TEXT_MIN_PAGES = 80  # KDP allows spine text only above 79 pages
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}

# Inches of spine thickness per page, from KDP's cover guidance.
PAPER_THICKNESS = {
    "white": 0.002252,
    "cream": 0.0025,
    "standard-color": 0.002252,
    "premium-color": 0.002347,
}


def gutter_margin(page_count: int) -> float:
    """KDP's minimum inside (gutter) margin, which grows with page count."""
    for limit, margin in ((150, 0.375), (300, 0.5), (500, 0.625), (700, 0.75)):
        if page_count <= limit:
            return margin
    return 0.875


def load_config(path: Path) -> dict:
    with path.open("rb") as f:
        cfg = tomllib.load(f)
    book = cfg.get("book", {})
    book.setdefault("trim_width", 8.5)
    book.setdefault("trim_height", 11.0)
    book.setdefault("paper", "white")
    book.setdefault("title", "")
    book.setdefault("author", "")
    book.setdefault("blank_backs", True)
    book.setdefault("art_margin", 0.5)
    book.setdefault("cover_background", "#FFFFFF")
    book.setdefault("spine_color", book["cover_background"])
    book.setdefault("spine_text_color", "#000000")
    if book["paper"] not in PAPER_THICKNESS:
        sys.exit(f"book.paper must be one of {', '.join(PAPER_THICKNESS)}")
    return book


def list_images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXTS and not p.name.startswith("."))


def prepare_image(path: Path, box_w_in: float, box_h_in: float, warnings: list[str]) -> Image.Image:
    """Open an image, flatten transparency onto white, and warn if it would print under 300 DPI."""
    img = Image.open(path)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode not in ("RGB", "L", "1"):
        img = img.convert("RGB")
    scale = min(box_w_in / (img.width / DPI), box_h_in / (img.height / DPI))
    effective_dpi = DPI / scale
    if effective_dpi < DPI - 1:
        warnings.append(
            f"{path.name}: prints at {effective_dpi:.0f} DPI; KDP wants 300. "
            f"Use at least {int(box_w_in * DPI)}x{int(box_h_in * DPI)} px."
        )
    return img


def draw_fitted(c: canvas.Canvas, img: Image.Image, x: float, y: float, w: float, h: float) -> None:
    """Draw img centered in the box (inches, origin bottom-left), keeping its aspect ratio."""
    scale = min(w / img.width, h / img.height)
    dw, dh = img.width * scale, img.height * scale
    c.drawImage(ImageReader(img), (x + (w - dw) / 2) * PT, (y + (h - dh) / 2) * PT, dw * PT, dh * PT)


def build_interior(book: dict, pages_dir: Path, out: Path, guides: bool) -> int:
    art = list_images(pages_dir)
    if not art:
        sys.exit(f"No images found in {pages_dir}/")

    # Each art page is a right-hand page; with blank_backs a blank left page follows it
    # so markers don't bleed through onto the next drawing.
    sequence: list[Path | None] = []
    for p in art:
        sequence.append(p)
        if book["blank_backs"]:
            sequence.append(None)
    while len(sequence) < MIN_PAGES or len(sequence) % 2:
        sequence.append(None)
    page_count = len(sequence)

    tw, th = book["trim_width"], book["trim_height"]
    pw, ph = tw + BLEED, th + 2 * BLEED  # bleed on top, bottom and outside edge only
    gutter = max(gutter_margin(page_count), book["art_margin"])
    outside = max(0.375, book["art_margin"])  # KDP: 0.375in outside margin with bleed
    warnings: list[str] = []

    c = canvas.Canvas(str(out), pagesize=(pw * PT, ph * PT))
    c.setTitle(book["title"] or "Interior")
    c.setAuthor(book["author"])
    for i, item in enumerate(sequence, start=1):
        recto = i % 2 == 1  # odd pages are right-hand pages
        # Trim box in page coords: on a recto the bleed is on the right, on a verso on the left.
        trim_x = 0 if recto else BLEED
        trim_y = BLEED
        left_m, right_m = (gutter, outside) if recto else (outside, gutter)
        if item is not None:
            box_w = tw - left_m - right_m
            box_h = th - 2 * outside
            img = prepare_image(item, box_w, box_h, warnings)
            draw_fitted(c, img, trim_x + left_m, trim_y + outside, box_w, box_h)
        if guides:
            c.setLineWidth(0.5)
            c.setStrokeColor(HexColor("#FF0000"))
            c.rect(trim_x * PT, trim_y * PT, tw * PT, th * PT)
            c.setStrokeColor(HexColor("#00A0FF"))
            c.rect((trim_x + left_m) * PT, (trim_y + outside) * PT,
                   (tw - left_m - right_m) * PT, (th - 2 * outside) * PT)
        c.showPage()
    c.save()

    for w in warnings:
        print("WARNING:", w)
    print(f"Interior: {out}  ({len(art)} drawings, {page_count} pages, "
          f"{pw:.3f} x {ph:.3f} in, gutter {gutter} in)")
    return page_count


def build_cover(book: dict, cover_dir: Path, page_count: int, out: Path, guides: bool) -> None:
    front = next((p for p in list_images(cover_dir) if p.stem.lower() == "front"), None) if cover_dir.exists() else None
    if front is None:
        print(f"Cover: skipped (add {cover_dir}/front.png)")
        return
    back = next((p for p in list_images(cover_dir) if p.stem.lower() == "back"), None)

    tw, th = book["trim_width"], book["trim_height"]
    spine = page_count * PAPER_THICKNESS[book["paper"]]
    cw = BLEED + tw + spine + tw + BLEED
    ch = BLEED + th + BLEED
    warnings: list[str] = []

    c = canvas.Canvas(str(out), pagesize=(cw * PT, ch * PT))
    c.setTitle(f"{book['title']} cover".strip())
    c.setFillColor(HexColor(book["cover_background"]))
    c.rect(0, 0, cw * PT, ch * PT, stroke=0, fill=1)

    # Back panel on the left, front panel on the right; art covers the panel plus its bleed.
    back_x, front_x = 0, BLEED + tw + spine
    panel_w, panel_h = BLEED + tw, ch
    if back:
        draw_cover_art(c, prepare_image(back, panel_w, panel_h, warnings), back_x, 0, panel_w, panel_h)
    draw_cover_art(c, prepare_image(front, panel_w, panel_h, warnings), front_x, 0, panel_w, panel_h)

    spine_x = BLEED + tw
    c.setFillColor(HexColor(book["spine_color"]))
    c.rect(spine_x * PT, 0, spine * PT, ch * PT, stroke=0, fill=1)
    if page_count >= SPINE_TEXT_MIN_PAGES and book["title"]:
        text = f"{book['title']}   {book['author']}".strip()
        size = min(0.6 * (spine - 0.125) * PT, 18)
        c.saveState()
        c.setFillColor(HexColor(book["spine_text_color"]))
        c.setFont("Helvetica-Bold", size)
        c.translate((spine_x + spine / 2) * PT, (ch / 2) * PT)
        c.rotate(-90)  # reads top-to-bottom, as on US books
        c.drawCentredString(0, -size * 0.35, text)
        c.restoreState()
    elif book["title"]:
        print(f"Cover: no spine text ({page_count} pages; KDP needs {SPINE_TEXT_MIN_PAGES}+)")

    if guides:
        c.setLineWidth(0.5)
        c.setStrokeColor(HexColor("#FF0000"))  # trim
        c.rect(BLEED * PT, BLEED * PT, (cw - 2 * BLEED) * PT, th * PT)
        c.line(spine_x * PT, 0, spine_x * PT, ch * PT)
        c.line((spine_x + spine) * PT, 0, (spine_x + spine) * PT, ch * PT)
        c.setStrokeColor(HexColor("#00A0FF"))  # keep text inside these
        s = 0.125
        c.rect((BLEED + s) * PT, (BLEED + s) * PT, (tw - 2 * s) * PT, (th - 2 * s) * PT)
        c.rect((front_x + s) * PT, (BLEED + s) * PT, (tw - 2 * s) * PT, (th - 2 * s) * PT)
    c.showPage()
    c.save()

    for w in warnings:
        print("WARNING:", w)
    print(f"Cover:    {out}  ({cw:.3f} x {ch:.3f} in, spine {spine:.4f} in, {book['paper']} paper)")


def draw_cover_art(c: canvas.Canvas, img: Image.Image, x: float, y: float, w: float, h: float) -> None:
    """Fill the panel edge to edge (crop overflow) so no background shows at the bleed."""
    scale = max(w / img.width, h / img.height)
    dw, dh = img.width * scale, img.height * scale
    c.saveState()
    p = c.beginPath()
    p.rect(x * PT, y * PT, w * PT, h * PT)
    c.clipPath(p, stroke=0, fill=0)
    c.drawImage(ImageReader(img), (x + (w - dw) / 2) * PT, (y + (h - dh) / 2) * PT, dw * PT, dh * PT)
    c.restoreState()


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=root / "book.toml")
    ap.add_argument("--pages", type=Path, default=root / "pages")
    ap.add_argument("--cover", type=Path, default=root / "cover")
    ap.add_argument("--out", type=Path, default=root / "build")
    ap.add_argument("--guides", action="store_true", help="draw trim (red) and safe (blue) lines for proofing")
    args = ap.parse_args()

    book = load_config(args.config)
    args.out.mkdir(parents=True, exist_ok=True)
    suffix = "-guides" if args.guides else ""
    page_count = build_interior(book, args.pages, args.out / f"interior{suffix}.pdf", args.guides)
    build_cover(book, args.cover, page_count, args.out / f"cover{suffix}.pdf", args.guides)


if __name__ == "__main__":
    main()
