"""Bounded, base-frame thumbnails for saved brushes.

Use only the currently displayed compatible atlases. These images are
editor-only previews, not a fresh source validation or a write permission.
"""
from PIL import Image, ImageDraw

from .graphics import fit_image
from ...core.tile_brush import check_word, sheet_identity, MAX_BRUSH_CELLS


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
    # Compose at the native tile size, then show it at a whole-number scale
    # (or 1x, centred and clipped): pixel art is never resampled fractionally.
    used = {word >> 8 for plane in planes for word in plane.words if word}
    native = max((sheets[slot][1] for slot in used), default=16)
    width, height = w*native, h*native
    result = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(result)
    for y in range(0, height, 8):
        for x in range(0, width, 8):
            color = "#777777" if (x//8+y//8)%2 else "#aaaaaa"
            draw.rectangle((x,y,min(x+7,width-1),min(y+7,height-1)), fill=color)
    tiles = {}
    for plane in planes:
        for y in range(h):
            for x in range(w):
                word = plane.words[y*w+x]
                if not word:
                    continue
                if word not in tiles:
                    atlas, tile_size = sheets[word >> 8]
                    tile = word & 255
                    columns = atlas.width // tile_size
                    tx, ty = (tile % columns)*tile_size, (tile // columns)*tile_size
                    image = atlas.crop((tx,ty,tx+tile_size,ty+tile_size)).convert("RGBA")
                    if tile_size != native:
                        if native % tile_size:
                            raise ValueError("Brush mixes tile sizes that are not whole multiples")
                        image = image.resize((native, native), Image.Resampling.NEAREST)
                    tiles[word] = image
                result.alpha_composite(tiles[word], (x*native, y*native))
    shown = fit_image(result, size, size, upscale=True, anchor="center")
    canvas = Image.new("RGBA", (size,size), (0,0,0,0))
    canvas.alpha_composite(shown, ((size-shown.width)//2,(size-shown.height)//2))
    canvas.info.update(shown.info)
    return canvas
