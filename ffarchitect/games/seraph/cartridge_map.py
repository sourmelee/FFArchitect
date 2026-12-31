"""FFKeymaker source checks and native-size previews of packed GBA map layers."""
import struct

from PIL import Image


def assess(project, name):
    land = project.map(name)
    issues = []
    dots = land.get("dots", 32)
    if dots == 32:
        for stem, picture in zip(land["sheets"], project.sheets(name, land)):
            small = picture.resize((picture.width//2, picture.height//2), Image.Resampling.NEAREST)
            if small.resize(picture.size, Image.Resampling.NEAREST).tobytes() != picture.tobytes():
                issues.append(f"{stem} uses 32 px art that cannot be halved exactly.")
    elif dots != 16:
        issues.append(f"Unsupported tile size of {dots} px.")
    if not issues:
        issues.append("The visible tiles meet the 16 px or exact double-size requirement.")
    omitted = {key for key in ("round", "view", "beyond", "behind", "moving", "levels", "lifts") if key in land}
    for layer in land["layers"]:
        omitted.update(f"layer {key}" for key in ("pace", "round") if key in layer)
        if layer.get("light"):
            omitted.add("light layers")
    if omitted:
        issues.append("FFKeymaker leaves out " + ", ".join(sorted(omitted)) + ".")
    issues.append("Only a build can confirm the 768 tile limit, colour changes, figures and cartridge size. "
                  "Field services and battle rules require separate engine support.")
    return f"{name} · FFKeymaker 0.0.9\n\n" + "\n\n".join(issues)


def _tiles(land):
    """GBA BIOS type 0x10. The map header bounds output to 48 KiB."""
    source = land.blob[land.pictures+4:land.blocks]
    out = bytearray()
    size = land.tiles*64
    pos = 0
    while len(out) < size:
        flags = source[pos]
        pos += 1
        for bit in range(7, -1, -1):
            if len(out) == size:
                break
            if flags & (1 << bit):
                word = (source[pos] << 8) | source[pos+1]
                pos += 2
                distance = (word & 4095) + 1
                length = (word >> 12) + 3
                if distance > len(out) or len(out)+length > size:
                    raise ValueError("Invalid compressed tile run")
                for _ in range(length):
                    out.append(out[-distance])
            else:
                out.append(source[pos])
                pos += 1
    if max(out) >= land.colours:
        raise ValueError("Tile colour outside this palette")
    return bytes(out)


def _pictures(land):
    try:
        pixels = _tiles(land)
    except IndexError as exc:
        raise ValueError("Truncated tile data") from exc
    colours = struct.unpack_from(f"<{land.colours}H", land.blob, land.palette)
    palette = [((c >> shift) & 31)*255//31 for c in colours for shift in (0, 5, 10)]
    cache = {}
    def square(block):
        if block >= land.squares:
            raise ValueError("Missing square in map layer")
        result = Image.new("RGBA", (16, 16))
        for q, entry in enumerate(struct.unpack_from("<4H", land.blob, land.blocks+8*block)):
            if entry not in cache:
                index = entry & 1023
                if index >= land.tiles:
                    raise ValueError("Missing tile in map square")
                pic = Image.frombytes("P", (8, 8), pixels[index*64:index*64+64])
                pic.putpalette(palette)
                pic.info["transparency"] = 0
                if entry & 1024:
                    pic = pic.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if entry & 2048:
                    pic = pic.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                cache[entry] = pic.convert("RGBA")
            result.paste(cache[entry], ((q%2)*8, (q//2)*8))
        return result
    return square


def palette(land, first, columns=12, rows=8):
    """A bounded page of the map's own 16-pixel squares, including transparent zero."""
    square = _pictures(land)
    result = Image.new("RGB", (columns*16, rows*16), "#354354")
    for i in range(min(columns*rows, land.squares-first)):
        pic = square(first+i)
        result.paste(pic, ((i%columns)*16, (i//columns)*16), pic)
    return result.resize((result.width*2, result.height*2), Image.Resampling.NEAREST)


def preview(land, left, top, width, height):
    """Read only the requested viewport. Actors are shown separately as markers."""
    if not (0 <= left < land.width and 0 <= top < land.height and 1 <= width <= 64 and 1 <= height <= 64):
        raise ValueError("Invalid viewport")
    result = Image.new("RGB", (width*16, height*16))
    picture = _pictures(land)
    cache = {}
    for layer in range(land.layers):
        for y in range(top, min(top+height, land.height)):
            for x in range(left, min(left+width, land.width)):
                block = land.square(layer, x, y)
                if block not in cache:
                    cache[block] = picture(block)
                tile = cache[block]
                result.paste(tile, ((x-left)*16, (y-top)*16), tile)
    return result
