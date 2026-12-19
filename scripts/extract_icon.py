#!/usr/bin/env python3
"""Extract the largest PNG from an ICO (or accept a PNG) and write Android mipmap icons."""

import argparse
import struct
from pathlib import Path

DENSITIES = ("mipmap-mdpi", "mipmap-hdpi", "mipmap-xxhdpi", "mipmap-xxxhdpi")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def largest_png_from_ico(data):
    count = struct.unpack_from("<H", data, 4)[0]
    entries = []
    for i in range(count):
        w, h, _colors, _reserved, _planes, _bpp, size, offset = struct.unpack_from(
            "<BBBBHHII", data, 6 + i * 16
        )
        entries.append((w or 256, h or 256, size, offset))
    entries.sort(key=lambda e: -e[0])
    for _w, _h, size, offset in entries:
        blob = data[offset:offset + size]
        if blob[:8] == PNG_MAGIC:
            return blob
    raise ValueError("No PNG frame found in ICO")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icon", required=True, help="Source .ico or .png")
    parser.add_argument("--res-dir", required=True, help="Android app/src/main/res directory")
    args = parser.parse_args()

    src = Path(args.icon).resolve()
    res = Path(args.res_dir).resolve()
    data = src.read_bytes()

    if data[:8] == PNG_MAGIC:
        png = data
    elif data[:4] == b"\x00\x00\x01\x00":
        png = largest_png_from_ico(data)
    else:
        raise SystemExit("Unsupported icon format; provide .ico or .png")

    print(f"source PNG: {len(png)} bytes")
    for density in DENSITIES:
        out_dir = res / density
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "ic_launcher.png").write_bytes(png)
        print("written:", out_dir / "ic_launcher.png")

    # Round icon is referenced only where present; keep dpi folders consistent.
    for density in DENSITIES[1:]:
        out_dir = res / density
        (out_dir / "ic_launcher_round.png").write_bytes(png)
        print("written:", out_dir / "ic_launcher_round.png")


if __name__ == "__main__":
    main()
