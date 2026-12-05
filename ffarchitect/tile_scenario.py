"""Bounded local checkpoint comparison for FFDeus tile replay captures."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw


def compare_tile_checkpoint(scenario: dict, original: Path, unchanged: Path, edited: Path) -> dict:
    """Compare one three-way checkpoint; no pixel equality is required across runtimes."""
    if not isinstance(scenario, dict) or scenario.get("format") != "ffarchitect.tile-checkpoint/1":
        raise ValueError("Unsupported tile checkpoint format")
    size = scenario.get("image_size")
    rects = scenario.get("allowed_rectangles")
    sample = scenario.get("sample")
    minimum = scenario.get("minimum_changed_pixels")
    if (not isinstance(size, list) or len(size) != 2 or any(type(v) is not int or v <= 0 for v in size)
            or not isinstance(rects, list) or not rects or type(minimum) is not int or minimum < 1
            or not isinstance(sample, dict)):
        raise ValueError("Invalid tile checkpoint expectations")
    for rect in rects:
        if (not isinstance(rect, list) or len(rect) != 4 or any(type(v) is not int for v in rect)
                or not (0 <= rect[0] < rect[2] <= size[0] and 0 <= rect[1] < rect[3] <= size[1])):
            raise ValueError("Invalid allowed rectangle")
    xy, after = sample.get("position"), sample.get("edited_rgb")
    if (not isinstance(xy, list) or len(xy) != 2 or any(type(v) is not int for v in xy)
            or not (0 <= xy[0] < size[0] and 0 <= xy[1] < size[1])
            or not any(r[0] <= xy[0] < r[2] and r[1] <= xy[1] < r[3] for r in rects)
            or not isinstance(after, list) or len(after) != 3
            or any(type(v) is not int or not 0 <= v <= 255 for v in after)):
        raise ValueError("Invalid expected sample")
    images = []
    for path in (original, unchanged, edited):
        with Image.open(path) as image:
            images.append(image.convert("RGB"))
    if any(list(image.size) != size for image in images):
        raise ValueError("Capture dimensions do not match checkpoint")
    baseline, repack, changed = images
    identical = ImageChops.difference(baseline, repack).getbbox() is None
    diff = ImageChops.difference(baseline, changed).convert("RGB")
    # RGB-to-luma can round a one-level blue difference to zero.
    channels = [channel.point(lambda p: 255 if p else 0) for channel in diff.split()]
    changed_mask = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    allowed = Image.new("L", baseline.size, 0)
    draw = ImageDraw.Draw(allowed)
    for x1, y1, x2, y2 in rects:
        draw.rectangle((x1, y1, x2 - 1, y2 - 1), fill=255)
    outside = ImageChops.subtract(changed_mask, allowed).getbbox()
    changed_pixels = changed_mask.histogram()[255]
    original_pixel, edited_pixel = baseline.getpixel(tuple(xy)), changed.getpixel(tuple(xy))
    sample_matches = edited_pixel == tuple(after) and original_pixel != edited_pixel
    passed = identical and outside is None and changed_pixels >= minimum and sample_matches
    return {"format": "ffarchitect.tile-result/1", "status": "pass" if passed else "fail",
            "baseline_equals_unchanged": identical, "changed_pixels": changed_pixels,
            "changes_outside_allowed_rectangles": outside is not None, "sample_matches": sample_matches,
            "evidence": [],
            "scope": "Capture comparison only; input identities and process provenance must be verified separately."}


def load_checkpoint(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
