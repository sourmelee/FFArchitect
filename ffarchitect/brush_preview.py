"""Bounded, base-frame thumbnails for saved brushes.

Use only the currently displayed compatible atlases. These images are
editor-only previews, not a fresh source validation or a write permission.
"""
from PIL import Image, ImageDraw

from .tile_brush import check_word, sheet_identity, MAX_BRUSH_CELLS


def brush_thumbnail(brush, info, sheets, *, size=96):
    return _thumbnail((brush,), info, sheets, size=size)


def structure_thumbnail(brush, info, sheets, *, size=96):
    """Composite native planes in layer order on a single checkerboard."""
    return _thumbnail(tuple(plane for _, plane in brush.planes), info, sheets, size=size)


def _thumbnail(planes, info, sheets, *, size):
    if type(size) is not int or not 16 <= size <= 192:
        raise ValueError("Invalid brush thumbnail size")
    if not planes:
        raise ValueError("No thumbnail planes")
    w, h = planes[0].width, planes[0].height
    if w < 1 or h < 1 or w*h*len(planes) > MAX_BRUSH_CELLS:
        raise ValueError("Invalid brush dimensions")
    for plane in planes:
        if (plane.width, plane.height) != (w, h) or len(plane.words) != w*h:
            raise ValueError("Invalid brush plane dimensions")
        for slot, identity in plane.identities:
            if sheet_identity(info, sheets, slot) != identity:
                raise ValueError("Brush atlas does not match the displayed map")
        for word in set(plane.words):
            check_word(word, sheets)
    scale = min(24, size / max(w, h))
    width, height = max(1, round(w*scale)), max(1, round(h*scale))
    result = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(result)
    for y in range(0, height, 8):
        for x in range(0, width, 8):
            color = "#777777" if (x//8+y//8)%2 else "#aaaaaa"
            draw.rectangle((x,y,min(x+7,width-1),min(y+7,height-1)), fill=color)
    tiles = {}
    for plane in planes:
        for y in range(h):
            y0, y1 = y*height//h, (y+1)*height//h
            if y0 == y1:
                continue
            for x in range(w):
                x0, x1 = x*width//w, (x+1)*width//w
                word = plane.words[y*w+x]
                if not word or x0 == x1:
                    continue
                key = word, x1-x0, y1-y0
                if key not in tiles:
                    atlas, native = sheets[word >> 8]
                    tile = word & 255
                    columns = atlas.width // native
                    tx, ty = (tile % columns)*native, (tile // columns)*native
                    image = atlas.crop((tx,ty,tx+native,ty+native)).convert("RGBA")
                    tiles[key] = image.resize((x1-x0,y1-y0), Image.Resampling.NEAREST)
                result.alpha_composite(tiles[key], (x0,y0))
    canvas = Image.new("RGBA", (size,size), (0,0,0,0))
    canvas.alpha_composite(result, ((size-width)//2,(size-height)//2))
    return canvas
