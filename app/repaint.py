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

from panky import ocr

CAPITALS = 0.7  # the height of a capital letter or digit, as a share of the font size


@lru_cache(maxsize=200)
def font(size: int) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(str(results.ROOT / "app/static/fonts/hanken-grotesk.woff2"), size)
    face.set_variation_by_axes([600])
    return face


def level(boxes: list[dict], size: tuple[int, int]) -> list[dict]:
    """The boxes as if the photo were straight: only then can rows and columns be compared."""
    corners = np.array([box["corners"] for box in boxes]).reshape(-1, 4, 2) * size
    lie = ocr.tilt(corners)
    if lie is None:
        return boxes
    a, b, top, bottom = lie
    slope = (a + b * np.clip(corners[:, :, 1].mean(axis=1), top, bottom))[:, None]
    middle = np.array(size) / 2
    x, y = np.moveaxis(corners - middle, 2, 0)
    turned = (np.stack([x + slope * y, y - slope * x], axis=2) + middle) / size
    return [box | {"corners": quad.tolist()} for box, quad in zip(boxes, turned, strict=True)]


def room(box: dict, boxes: list[dict]) -> tuple[float, float]:
    """Where the next text in the same row ends on the left and starts on the right, or the page's."""
    ys = [y for _, y in box["corners"]]
    (start, _), (end, _) = box["corners"][:2]
    top, bottom = sum(sorted(ys)[:2]) / 2, sum(sorted(ys)[2:]) / 2
    touch = 0.15 * (bottom - top)
    lefts = [min(x for x, _ in other["corners"]) for other in boxes]
    rights = [max(x for x, _ in other["corners"]) for other in boxes]
    row = [
        n
        for n, other in enumerate(boxes)
        if other is not box
        and min(y for _, y in other["corners"]) < bottom - touch
        and max(y for _, y in other["corners"]) > top + touch
    ]
    before = [rights[n] for n in row if rights[n] <= start + 0.005] + [min(lefts) - 0.01]
    after = [lefts[n] for n in row if lefts[n] >= end - 0.005] + [max(rights) + 0.01]
    return max(before) + 0.008, min(after) - 0.008


def at_the_right(box: dict, boxes: list[dict]) -> bool:
    """Whether the text stands in a column whose lines end, and do not start, at the same place."""
    (start, top), (end, _) = box["corners"][:2]
    near = [o["corners"] for o in boxes if o is not box and abs(o["corners"][0][1] - top) < 0.08]
    ends = sum(abs(other[1][0] - end) < 0.004 for other in near)
    return ends > sum(abs(other[0][0] - start) < 0.004 for other in near)


def apart(page: np.ndarray, boxes: list[dict]) -> list[dict]:
    """Two boxes of a row can overlap a little: they are parted where there is the least ink."""
    height, width = page.shape[:2]
    boxes = [box | {"corners": [list(corner) for corner in box["corners"]]} for box in boxes]
    for left in boxes:
        (x0, top), (x1, _), _, (_, bottom) = left["corners"]
        for right in boxes:
            (x2, other_top), (x3, _), _, (_, other_bottom) = right["corners"]
            shared = min(bottom, other_bottom) - max(top, other_top)
            if not (
                x0 < x2 < x1 < x3 and shared > 0.6 * min(bottom - top, other_bottom - other_top)
            ):
                continue
            rows = slice(int(max(top, other_top) * height), int(min(bottom, other_bottom) * height))
            first = int(x2 * width)
            overlap = page[rows, first : int(x1 * width) + 1].astype(float)
            if not overlap.size:
                continue
            ink = np.abs(overlap - np.median(page[rows], axis=(0, 1))).sum(axis=(0, 2))
            empty = np.flatnonzero(ink <= ink.min() + 0.05 * np.ptp(ink))
            split = (first + float(empty.mean())) / width
            for box, (near, far) in ((left, (1, 2)), (right, (0, 3))):
                start, end = box["corners"][0][0], box["corners"][1][0]
                box["corners"][near][0] = box["corners"][far][0] = split
                new_start, new_end = box["corners"][0][0], box["corners"][1][0]
                if "characters" in box and new_end > new_start:
                    box["characters"] = [
                        (start + c * (end - start) - new_start) / (new_end - new_start)
                        for c in box["characters"]
                    ]
            x1 = split
    return boxes


def cut(
    ink: np.ndarray, text: str, characters: list[float], first: int, last: int
) -> tuple[int, int]:
    """The columns from one character to another, cut where there is the least ink between two.
    The text has no spaces."""
    width = len(ink)
    middles = [min(max(c, 0), 1) * width for c in characters]

    def gap(n: int) -> int:
        """Between a character and the next, where their widths say: a 0 or d is hollow inside."""
        before, after = font(100).getlength(text[n]), font(100).getlength(text[n + 1])
        distance = middles[n + 1] - middles[n]
        border = middles[n] + distance * before / (before + after)
        start, end = int(border - 0.2 * distance), int(border + 0.2 * distance)
        columns = np.pad(ink[start : end + 1], 1, mode="edge")
        return start + int(np.argmin(np.convolve(columns, np.ones(3), "valid")))

    start = 0 if first == 0 else gap(first - 1)
    end = width if last == len(characters) - 1 else gap(last)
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
    boxes = apart(np.asarray(original), boxes)
    printed = level(boxes, page.size)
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
        # The paper is the most common shade; the edges may be the lines of a table.
        shades = pixels.reshape(-1, 3)
        shades = shades[np.argsort(shades.sum(axis=1), kind="stable")]
        light, share = shades.sum(axis=1), len(shades) * 2 // 5
        common = int(np.argmin(light[share:] - light[:-share]))
        paper = np.median(shades[common : common + share], axis=0)
        grain = float(np.median(np.abs(np.diff(pixels[:, :, 1], axis=1))))
        contrast = np.abs(pixels - paper).sum(axis=2)
        # The line of a table above or below the text is left alone.
        ruled = np.flatnonzero((contrast > 0.25 * contrast.max()).mean(axis=1) > 0.9)
        above, below = ruled[ruled < 0.25 * height], ruled[ruled >= 0.75 * height]
        top = int(above[-1]) + 2 if len(above) else 0
        bottom = int(below[0]) - 1 if len(below) else height
        if bottom - top < height:
            step = down / height
            corners = corners + np.array([step * top] * 2 + [step * (bottom - height)] * 2)
            down, height = corners[3] - corners[0], bottom - top
            strip = strip.crop((0, top, width, bottom))
            pixels, contrast = pixels[top:bottom], contrast[top:bottom]
        strongest = contrast >= np.percentile(contrast, 96)
        colour = tuple(int(v) for v in pixels[strongest].mean(axis=0))

        pieces: list[str | Image.Image] = []
        letters = "".join(box["text"].split())
        middle = height / 2
        for piece in re.split(r"(\{\d+\})", line):
            if not re.fullmatch(r"\{\d+\}", piece):
                pieces.append(piece)
                continue
            start, end = values[int(piece[1:-1]) - 1]
            first = len("".join(box["text"][:start].split()))
            last = len("".join(box["text"][:end].split())) - 1
            left, right = cut(contrast.sum(axis=0), letters, box["characters"], first, last)
            pieces.append(strip.crop((left, 0, right, height)))
            rows = contrast[:, left:right].sum(axis=1)
            rows = np.flatnonzero(rows > 0.3 * rows.max())
            if len(rows):
                middle = (rows[0] + rows[-1] + 1) / 2

        # Capitals and digits show the size of the print; other text shows it by its length.
        inked = np.flatnonzero(contrast.max(axis=0) > 0.5 * contrast.max())
        size = 100 * (inked[-1] - inked[0] + 1) / max(1, font(100).getlength(box["text"]))
        if box["text"].isupper():
            rows = np.flatnonzero(contrast.max(axis=1) > 0.5 * contrast.max())
            size = min(size, (rows[-1] - rows[0] + 1) / CAPITALS)
        size = max(6, round(min(max(size, height * 0.6), height * 0.85)))
        length = sum(font(size).getlength(p) if isinstance(p, str) else p.width for p in pieces)
        needed = int(length) + 3
        unit, margins = along / np.hypot(*along), [int(inked[0]), int(width - 1 - inked[-1])]
        spare = [0, 0]  # how far the text may go on to the left and to the right
        if abs(along[0]) > abs(along[1]):  # not a line that runs up the page
            straight = level(now + boxes[len(now) :], page.size)
            here = straight[len(now)]
            for side, end in enumerate(room(here, straight)):
                beyond = int((end - here["corners"][side][0]) * page.width * (1 if side else -1))
                if beyond < 1:
                    continue
                # Nothing else may be painted over: no line of a table, and no trace of a forgery.
                inner = corners[side], corners[3 - side]
                outer = [corner + (unit if side else -unit) * beyond for corner in inner]
                quad = [float(v) for c in (inner[0], inner[1], outer[1], outer[0]) for v in c]
                free = original.transform((beyond, height), Image.Transform.QUAD, quad)
                core = np.asarray(free).astype(float)[height // 4 : -height // 4]
                taken = np.median(np.abs(core - paper).sum(axis=2), axis=0) > max(
                    0.1 * contrast.max(), 4 * np.median(contrast)
                )
                spare[side] = max(0, int(np.argmax(taken)) - 2) if taken.any() else beyond
        missing = needed - width
        to_left = (
            at_the_right(printed[len(now)], printed) or missing + margins[0] > spare[1] < spare[0]
        )
        grow = max(0, missing + margins[to_left])
        first = min(grow, spare[0]) if to_left else max(0, min(grow - spare[1], spare[0]))
        last = min(grow - first, spare[1])
        space = width + first + last

        noise = np.random.default_rng(0).normal(0, grain, (height, max(space, needed), 1))
        blank = Image.fromarray(np.clip(paper + noise, 0, 255).astype(np.uint8))
        patch = blank.copy()
        start = patch.width - needed - margins[1] + 2 if to_left else margins[0] - 1
        start = min(max(0, start), patch.width - needed)
        x, draw = float(start), ImageDraw.Draw(patch)
        for piece in pieces:
            if isinstance(piece, str):
                base = middle + CAPITALS * size / 2
                if re.search("[gjpqy]", piece):  # their tails stay on the line
                    base = min(base, height - 0.2 * size)
                draw.text((x, base), piece, colour, font(size), anchor="ls")
                x += font(size).getlength(piece)
            else:
                patch.paste(piece, (round(x), 0))
                x += piece.width
        if patch.width > space:
            lower = round(height * space / patch.width)
            smaller = patch.resize((space, lower), Image.Resampling.LANCZOS)
            patch = blank.crop((0, 0, space, height))
            patch.paste(smaller, (0, (height - lower) // 2))

        angle = -np.degrees(np.arctan2(unit[1], unit[0]))
        corner = corners[0] - unit * first
        centre = corner + unit * patch.width / 2 + down / 2
        begin, ends = unit * start, unit * min(start + needed, patch.width)
        moved = [corner + begin, corner + ends, corner + ends + down, corner + begin + down]
        now.append(box | {"corners": (np.array(moved) / page.size).round(4).tolist()})
        if abs(angle) > 0.15:
            patch = patch.convert("RGBA").rotate(
                angle, expand=True, resample=Image.Resampling.BICUBIC
            )
        corner = np.round(centre - np.array(patch.size) / 2).astype(int).tolist()
        page.paste(patch, corner, patch if patch.mode == "RGBA" else None)
    return now
