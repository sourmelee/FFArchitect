"""Read the JSON layouts and PNG sheets written by FFOracle's Record Keeper tiles tool."""
from pathlib import Path, PureWindowsPath

from .format import checker, checking, check_tiles, fingerprint, read_json, regular, sheet


def check_map_name(name):
    check = checker()
    if (not isinstance(name, str) or not check.FILE.fullmatch(name + ".json")
            or check.FFD_NAMES.fullmatch(name + ".png")):
        raise ValueError("Choose a map name with lowercase letters, digits, hyphens or underscores")


def blank_map(name, sheets, size, dots):
    check_map_name(name)
    w, h = size
    if not all(type(v) is int and 1 <= v <= 1024 for v in (w, h)):
        raise ValueError("Map width and height must be between 1 and 1024")
    return {"map": name, "size": [w, h], "dots": dots, "sheets": list(sheets),
            "layers": [{"under": under, "tiles": [[0] * w for _ in range(h)]} for under in (True, False)],
            "walls": ["." * w for _ in range(h)],
            "start": {"x": w//2, "y": h//2, "facing": "down"}}


def read_layout(name, path):
    """Keep the original tile words. Only the local build gets new sheet names."""
    path = Path(path)
    regular(path)
    data = read_json(path)
    with checking() as check:
        if (not check.FILE.fullmatch(name + ".json") or len(name) > 59
                or check.FFD_NAMES.fullmatch(name + ".png")):
            raise ValueError("Use a short map name with lowercase letters, digits, hyphens or underscores")
        w, h = data["width"], data["height"]
        if not all(type(v) is int and 1 <= v <= 1024 for v in (w, h)):
            raise ValueError("A layout must be between 1 and 1024 squares on each side")
        layers = []
        if not isinstance(data["layers"], list) or not 1 <= len(data["layers"]) <= 8:
            raise ValueError("A layout needs one to eight layers")
        for layer in data["layers"]:
            words = layer["words"]
            if type(layer["overhead"]) is not bool or not isinstance(words, list) or len(words) != w * h:
                raise ValueError("Expected FFOracle's flat tile words and overhead flag for each layer")
            layers.append({"under": not layer["overhead"], "tiles": [words[i:i+w] for i in range(0, len(words), w)]})
        layers.sort(key=lambda layer: not layer["under"])
        files = data["sheets"]
        if not isinstance(files, list) or not 1 <= len(files) <= 255:
            raise ValueError("A layout needs 1 to 255 sheets")
        paths = []
        for filename in files:
            if (not isinstance(filename, str) or PureWindowsPath(filename).name != filename
                    or ":" in filename or not filename.lower().endswith(".png")):
                raise ValueError("Each sheet must be a plain PNG filename")
            paths.append(path.parent.parent / filename)
        names = [f"{name}-{i+1}" for i in range(len(files))]
        # There is no collision information in this format. A ground tile is a first guess only.
        ground = [layer["tiles"] for layer in layers if layer["under"]]
        walls = ["".join("." if any(g[y][x] for g in ground) else "#" for x in range(w)) for y in range(h)]
        free = ((x, y) for y in range(h) for x in range(w) if walls[y][x] == ".")
        start = min(free, key=lambda p: abs(2*p[0]-w) + abs(2*p[1]-h), default=None)
        if start is None:
            raise ValueError("No ground tile for the party's starting square")
        result = check.map_written(name, {"map": name, "size": [w, h], "dots": 32, "sheets": names,
                                          "layers": layers, "walls": walls,
                                          "start": {"x": start[0], "y": start[1], "facing": "down"}})
        images = [sheet(file, 32) for file in paths]
        if any(image.size != (512, 512) for image in images):
            raise ValueError("A Record Keeper sheet must contain 16 rows of 16 tiles")
        check_tiles(result, images)
        return result, paths, fingerprint([path, *paths])
