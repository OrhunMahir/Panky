"""Draws an invoice page in another language, in the colours, size and angle of the printed text.

Only words are written anew. Every value (number, date, IBAN, reference, name, address) is cut out of
the page and moved to its place in the translated line, so that the worker always sees the real one.
"""

import re
from functools import lru_cache

import numpy as np
import results
import translate
from PIL import Image, ImageDraw, ImageFont

CAPITALS = 0.7  # the height of a capital letter or digit, as a share of the font size


@lru_cache(maxsize=200)
def font(size: int) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(str(results.ROOT / "app/static/fonts/hanken-grotesk.woff2"), size)
    face.set_variation_by_axes([600])
    return face


def room_right(box: dict, boxes: list[dict]) -> float:
    """Where the next text in the same row starts, or the text of the page ends."""
    ys = [y for _, y in box["corners"]]
    middle, end = sum(ys) / 4, box["corners"][1][0]
    page_end = max(x for other in boxes for x, _ in other["corners"]) + 0.01
    rows = [other["corners"] for other in boxes if other is not box]
    starts = [
        min(x for x, _ in row)
        for row in rows
        if min(y for _, y in row) < middle < max(y for _, y in row)
    ]
    return min([start for start in starts if start >= end - 0.005] + [page_end]) - 0.008


def cut(ink: np.ndarray, characters: list[float], first: int, last: int) -> tuple[int, int]:
    """The columns from one character to another, cut where there is the least ink between two."""
    width = len(ink)
    middles = [0.0, *(min(max(c, 0), 1) * width for c in characters), float(width)]

    def gap(before: float, after: float) -> int:
        columns = np.pad(ink[int(before) : int(after) + 1], 1, mode="edge")
        return int(before) + int(np.argmin(np.convolve(columns, np.ones(3), "valid")))

    start = 0 if first == 0 else gap(middles[first], middles[first + 1])
    end = width if last == len(characters) - 1 else gap(middles[last + 1], middles[last + 2])
    blank = np.percentile(ink, 5)
    inked = np.flatnonzero(ink[start:end] - blank > 0.06 * (ink.max() - blank))
    if not len(inked):
        return start, end
    return max(start, start + int(inked[0]) - 2), min(end, start + int(inked[-1]) + 3)


def paint(
    page: Image.Image, result: dict, boxes: list[dict], source: str, target: str
) -> list[dict]:
    """Translate the page. Returns the boxes as they are now: a translated line has another length."""
    original, names, now = page.copy(), translate.own_names(result), []
    for box in boxes:
        line = translate.translated(box["text"], names, source, target)
        corners = np.array(box["corners"]) * page.size
        along, down = corners[1] - corners[0], corners[3] - corners[0]
        width, height = int(np.hypot(*along)), int(np.hypot(*down))
        values = translate.template(box["text"], names)[1]
        if not line or min(width, height) < 4 or (values and "characters" not in box):
            now.append(box)
            continue

        # The printed line, turned level, and what is paper and what is ink on it.
        quad = [float(v) for corner in (0, 3, 2, 1) for v in corners[corner]]
        strip = original.transform(
            (width, height), Image.Transform.QUAD, quad, Image.Resampling.BICUBIC
        )
        pixels = np.asarray(strip).astype(float)
        edge = max(1, height // 10)
        border = np.concatenate([pixels[:edge], pixels[-edge:]]).reshape(-1, 3)
        paper, grain = np.median(border, axis=0), float(np.median(np.abs(np.diff(border[:, 1]))))
        contrast = np.abs(pixels - paper).sum(axis=2)
        strongest = contrast >= np.percentile(contrast, 96)
        colour = tuple(int(v) for v in pixels[strongest].mean(axis=0))

        pieces: list[str | Image.Image] = []
        middle = height / 2
        for piece in re.split(r"(\{\d+\})", line):
            if not re.fullmatch(r"\{\d+\}", piece):
                pieces.append(piece)
                continue
            start, end = values[int(piece[1:-1]) - 1]
            first = len("".join(box["text"][:start].split()))
            last = len("".join(box["text"][:end].split())) - 1
            left, right = cut(contrast.sum(axis=0), box["characters"], first, last)
            pieces.append(strip.crop((left, 0, right, height)))
            rows = contrast[:, left:right].sum(axis=1)
            rows = np.flatnonzero(rows > 0.3 * rows.max())
            middle = (rows[0] + rows[-1] + 1) / 2

        # Capitals and digits show the size of the print; other text shows it by its length.
        inked = np.flatnonzero(contrast.max(axis=0) > 0.5 * contrast.max())
        size = 100 * (inked[-1] - inked[0] + 1) / max(1, font(100).getlength(box["text"]))
        if box["text"].isupper():
            rows = np.flatnonzero(contrast.max(axis=1) > 0.5 * contrast.max())
            size = min(size, (rows[-1] - rows[0] + 1) / CAPITALS)
        size = max(6, round(min(max(size, height * 0.6), height * 0.85)))
        room = width
        if abs(along[0]) > abs(along[1]):  # not a line that runs up the page
            room = max(width, int(room_right(box, boxes) * page.width - corners[0][0]))
            # Nothing else may be painted over: no line of a table, and no trace of a forgery.
            beside = corners[0] + along * room / width, corners[3] + along * room / width
            quad = [float(v) for c in (corners[1], corners[2], beside[1], beside[0]) for v in c]
            if room > width:
                size_beside = (room - width, height)
                free = original.transform(size_beside, Image.Transform.QUAD, quad)
                core = np.asarray(free).astype(float)[height // 4 : -height // 4]
                taken = np.median(np.abs(core - paper).sum(axis=2), axis=0) > max(
                    0.1 * contrast.max(), 4 * np.median(np.abs(border - paper).sum(axis=1))
                )
                room = width + int(np.argmax(taken)) - 2 if taken.any() else room
                room = max(room, width)

        length = sum(font(size).getlength(p) if isinstance(p, str) else p.width for p in pieces)
        needed = int(length + inked[0]) + 2
        noise = np.random.default_rng(0).normal(0, grain, (height, max(width, needed), 1))
        blank = Image.fromarray(np.clip(paper + noise, 0, 255).astype(np.uint8))
        patch = blank.copy()
        x, draw = float(max(0, inked[0] - 1)), ImageDraw.Draw(patch)
        for piece in pieces:
            if isinstance(piece, str):
                base = middle + CAPITALS * size / 2
                draw.text((x, base), piece, colour, font(size), anchor="ls")
                x += font(size).getlength(piece)
            else:
                patch.paste(piece, (round(x), 0))
                x += piece.width
        if patch.width > room:
            lower = round(height * room / patch.width)
            smaller = patch.resize((room, lower), Image.Resampling.LANCZOS)
            patch = blank.crop((0, 0, room, height))
            patch.paste(smaller, (0, (height - lower) // 2))

        unit = along / np.hypot(*along)
        angle = -np.degrees(np.arctan2(unit[1], unit[0]))
        centre = corners[0] + unit * patch.width / 2 + down / 2
        ends = unit * min(needed, patch.width)
        moved = [corners[0], corners[0] + ends, corners[3] + ends, corners[3]]
        now.append(box | {"corners": (np.array(moved) / page.size).round(4).tolist()})
        if abs(angle) > 0.15:
            patch = patch.convert("RGBA").rotate(
                angle, expand=True, resample=Image.Resampling.BICUBIC
            )
        corner = np.round(centre - np.array(patch.size) / 2).astype(int).tolist()
        page.paste(patch, corner, patch if patch.mode == "RGBA" else None)
    return now
