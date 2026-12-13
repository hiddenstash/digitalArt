# digitalArt

Tools for building a coloring book for Amazon KDP (paperback).

## Setup

```
pip install -r requirements.txt
```

## Add your art

- `pages/`: one image per coloring page (PNG, JPG or TIFF). Pages are built in filename
  order, so name them `001-cat.png`, `002-owl.png`, ...
  For 8.5 x 11 in, export each drawing at **2250 x 3000 px or larger** (300 DPI).
- `cover/front.png` (required) and `cover/back.png` (optional): each panel is
  8.625 x 11.25 in including bleed, so **2588 x 3375 px** for 8.5 x 11.
  Keep text 0.25 in (75 px) away from every edge.
- `book.toml`: title, author, trim size, paper type, colors.

## Build

```
python tools/build_book.py            # build/interior.pdf and build/cover.pdf
python tools/build_book.py --guides   # proof copies with trim (red) and safe (blue) lines
```

What the script does:

- Interior page size = trim + 0.125 in bleed (8.625 x 11.25 in for 8.5 x 11).
- Every drawing goes on a right-hand page, with a blank page behind it.
- Pads to an even page count and KDP's 24-page minimum.
- Keeps art inside KDP's margins (the inside margin grows with page count).
- Warns when an image would print below 300 DPI.
- Cover width = bleed + back + spine + front + bleed, where spine = pages x paper thickness.
  Example: 92 pages on white paper -> spine 0.207 in -> cover 17.457 x 11.25 in.
- Adds spine text only at 80+ pages (KDP's rule).

## Uploading to KDP

Choose **Bleed** for the interior and the same paper type as in `book.toml`,
then upload `build/interior.pdf` and `build/cover.pdf` (not the `-guides` versions).
