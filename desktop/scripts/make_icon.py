#!/usr/bin/env python3
"""Draws the desktop app's source icon (a 1024 pixel PNG) from the hub's own icon design (hubweb/app_icons.py: three spokes from a hub on a
rounded green square), so the repository keeps no image files for it. `npx tauri icon` then makes every size each system wants from it.

    python3 desktop/scripts/make_icon.py desktop/src-tauri/app-icon.png [size]"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hubweb import app_icons  # noqa: E402  (the hub's own drawing code)


def draw(size):
    unit = 32 / size
    rows = []
    for y in range(size):
        row = bytearray(b'\0')
        py = (y + .5) * unit
        for x in range(size):
            px = (x + .5) * unit
            cover = max(0, min(1, .5 - app_icons._square(px, py) / unit))
            white = max(0, min(1, .5 - app_icons._hub(px, py) / unit)) if cover else 0
            row += bytes([round(g * (1 - white) + w * white) for g, w in zip(app_icons.GREEN, app_icons.WHITE)] + [round(255 * cover)])
        rows.append(bytes(row))
    return app_icons._png(size, rows)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    size = int(argv[2]) if len(argv) > 2 else 1024
    out = Path(argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(draw(size))
    print(f'{out}: {size}x{size}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
