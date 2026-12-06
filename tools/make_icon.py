"""Génère resources/icons/nexus.png et nexus.ico (Python pur, sans dépendance)."""
import struct
import zlib
from pathlib import Path

S = 256


def inside_rrect(x, y, r=52):
    cx = min(max(x, r), S - 1 - r)
    cy = min(max(y, r), S - 1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def build():
    rows = []
    for y in range(S):
        row = bytearray([0])
        for x in range(S):
            if not inside_rrect(x, y):
                row += b"\x00\x00\x00\x00"
                continue
            t = (x + y) / (2 * S)
            r = int(47 + (139 - 47) * t * 0.9)
            g = int(123 + (92 - 123) * t * 0.9)
            b = int(255 + (246 - 255) * t)
            d = min(seg_dist(x, y, 78, 188, 78, 68), seg_dist(x, y, 178, 188, 178, 68),
                    seg_dist(x, y, 78, 68, 178, 188))
            if d < 15:
                r, g, b = 255, 255, 255
            row += bytes([r, g, b, 255])
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", S, S, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "resources" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    png = build()
    (out / "nexus.png").write_bytes(png)
    ico = struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22) + png
    (out / "nexus.ico").write_bytes(ico)
    print("Icônes générées :", out)
