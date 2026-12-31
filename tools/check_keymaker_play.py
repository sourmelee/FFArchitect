"""Play a trusted form 8 cartridge through FFKeymaker's headless mGBA runner."""
import argparse
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ffarchitect.games.seraph.cartridge import Cartridge  # noqa: E402

STEPS = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}


def script(cart, direction):
    lines = ["until 0203fc00 75 900", "run 90", "peek 0203fc00 64", "shot start"]
    screens = []
    if cart.fields:
        peek = f"peek 0203e000 {56 + 4*cart.slots}"
        lines.append(peek)
        screens.append(0)
        if cart.pages:
            keys = [("START", 1)]
            if 1 in cart.pages:
                # The menu selects the first command below the top section.
                offset = (cart.pages.index(1)-cart.initial_page) % len(cart.pages)
                keys.extend([("DOWN", 1)] * offset)
                keys.extend([("A", 2), ("B", 1)])
            keys.append(("B", 0))
            for key, screen in keys:
                lines.extend([f"run 3 {key}", "run 5", peek])
                screens.append(screen)
                if screen == 2:
                    lines.append("shot bag")
    if direction:
        lines.extend([f"run 3 {direction}", "run 30", "peek 0203fc00 64", "shot moved"])
    return "\n".join(lines)+"\n", screens


def check(cart, output, screens, direction):
    """Compare the engine's field and game records against the loaded bytes."""
    records = {"0203fc00": [], "0203e000": []}
    for line in output.splitlines():
        if line.endswith(": late"):
            raise ValueError("The engine did not reach the field in 900 frames.")
        if line.startswith("peek "):
            name, data = line[5:].split(":", 1)
            records[name].append(bytes.fromhex(data))
    field, game = records.values()
    if len(field) != 1 + bool(direction) or len(game) != len(screens):
        raise ValueError("Incomplete emulator output.")
    x, y, facing = cart.maps[cart.start].start
    for i, data in enumerate(field):
        if len(data) != 64 or data[:4] != b"KMST":
            raise ValueError("Missing FFKeymaker field state.")
        actual = (*struct.unpack_from("<hhB", data, 12), struct.unpack_from("<H", data, 20)[0])
        if i:
            dx, dy = STEPS[direction]
            x, y, facing = x+dx, y+dy, list(STEPS).index(direction)
        if actual != (x, y, facing, cart.start):
            raise ValueError(f"Unexpected field state {actual}. Check the start and requested step.")
    values = [entry.read(cart.data) for entry in cart.fields]
    for screen, data in zip(screens, game):
        if len(data) != 56+4*cart.slots or data[:4] != b"KMGA" or data[13] != screen:
            raise ValueError(f"Expected menu screen {screen}.")
        if (struct.unpack_from("<I", data, 4)[0] != values[0] or data[28] != len(cart.party)
                or struct.unpack_from("<H", data, 30)[0] != cart.slots):
            raise ValueError("Starting gil or party size differs from the cartridge.")
        for i, index in enumerate(cart.party):
            if struct.unpack_from("<BxHH", data, 32+6*i) != tuple(values[index:index+3]):
                raise ValueError(f"Member {i+1} differs from the cartridge.")
        bag = [(i, number, count) for i, (number, count, held) in enumerate(
            struct.iter_unpack("<HBB", data[56:])) if held]
        if bag != sorted(cart.bag):
            raise ValueError("Starting bag differs from the cartridge.")


def run(cart, runner, direction=None, wsl=None):
    commands, screens = script(cart, direction)
    with tempfile.TemporaryDirectory(prefix="ffarchitect-mgba-") as directory:
        root = Path(directory)
        (root/"test.gba").write_bytes(cart.data)
        (root/"test.txt").write_text(commands, encoding="ascii")
        prefix = ["wsl.exe", "-d", wsl, "--exec"] if wsl else []
        result = subprocess.run([*prefix, runner, "test.gba", "test.txt", "."],
                                cwd=root, capture_output=True, timeout=60)
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace").strip() or "mGBA runner failed.")
        check(cart, result.stdout.decode(), screens, direction)
        captures = ["start"]
        if 2 in screens:
            captures.append("bag")
        if direction:
            captures.append("moved")
        for name in captures:
            with Image.open(root/f"{name}.ppm") as image:
                if image.size != (240, 160) or len(image.getcolors(65536)) < 2:
                    raise ValueError(f"Unexpected {name} screen.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cartridge", type=Path)
    parser.add_argument("--runner", required=True, help="Absolute path of FFKeymaker's gbarun")
    parser.add_argument("--wsl", help="Run the Linux binary in this WSL distribution")
    parser.add_argument("--step", choices=STEPS, help="Expect one unobstructed step on the starting map")
    args = parser.parse_args()
    try:
        cart = Cartridge.open(args.cartridge)
        run(cart, args.runner, args.step, args.wsl)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"mGBA check failed: {exc}\n")
    print(f"mGBA verified map {cart.start}, start {cart.maps[cart.start].start}")
    if cart.fields:
        print(f"Gil, {len(cart.party)} members and {len(cart.bag)} bag stacks verified.")
    if cart.pages:
        print("Menu and return verified." if 1 not in cart.pages else "Menu, bag and return verified.")
    if args.step:
        print(f"One step {args.step} verified.")


if __name__ == "__main__":
    main()
