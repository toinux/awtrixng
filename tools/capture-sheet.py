#!/usr/bin/env python3
"""Stack AWTRIX framebuffer PNGs into one enlarged contact sheet and print per-frame stats.

Usage: tools/capture-sheet.py [-o sheet.png] [--scale N] [--every K] capture.png...

Stats per frame: lit pixels, black pixels (often "inside" or empty areas), brightest channel
(a value near 0 on a lit frame means a fade). Standard library only: no PIL needed.
"""
import argparse
import struct
import sys
import zlib


def read_png(path):
    """Return (width, height, rows of (r, g, b)) for an 8-bit RGB/RGBA non-interlaced PNG."""
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    pos, idat = 8, b""
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or color not in (2, 6) or interlace:
                raise ValueError(f"{path}: only 8-bit RGB/RGBA non-interlaced PNGs")
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    bpp = 3 if color == 2 else 4
    stride = width * bpp
    prev = bytearray(stride)
    rows, off = [], 0
    for _ in range(height):
        filt = raw[off]
        line = bytearray(raw[off + 1:off + 1 + stride])
        off += 1 + stride
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if filt == 1:
                line[i] = (line[i] + a) & 255
            elif filt == 2:
                line[i] = (line[i] + b) & 255
            elif filt == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif filt == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x * bpp:x * bpp + 3]) for x in range(width)])
        prev = line
    return width, height, rows


def write_png(path, width, lines):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    raw = b"".join(b"\0" + line for line in lines)
    with open(path, "wb") as out:
        out.write(b"\x89PNG\r\n\x1a\n")
        out.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, len(lines), 8, 2, 0, 0, 0)))
        out.write(chunk(b"IDAT", zlib.compress(raw)))
        out.write(chunk(b"IEND", b""))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+")
    parser.add_argument("-o", "--output", help="contact sheet PNG (omit for stats only)")
    parser.add_argument("--scale", type=int, default=8, help="pixel size in the sheet (default 8)")
    parser.add_argument("--every", type=int, default=1, help="keep one frame in K (default 1)")
    args = parser.parse_args()

    sheet, sheet_width = [], None
    for path in args.files[::args.every]:
        width, height, rows = read_png(path)
        pixels = [px for row in rows for px in row]
        black = sum(1 for px in pixels if px == (0, 0, 0))
        peak = max(max(px) for px in pixels)
        print(f"{path}: {width}x{height} lit {len(pixels) - black} black {black} peak {peak}")
        if not args.output:
            continue
        if sheet_width not in (None, width * args.scale):
            sys.exit(f"{path}: width differs from earlier frames")
        sheet_width = width * args.scale
        for row in rows:
            line = b"".join(bytes(px) * args.scale for px in row)
            sheet.extend([line] * args.scale)
        sheet.extend([bytes((90, 90, 90)) * sheet_width] * max(2, args.scale // 2))
    if args.output:
        write_png(args.output, sheet_width, sheet)
        print(f"sheet: {args.output}")


if __name__ == "__main__":
    main()
