"""xviewer のアイコン (SVG と PNG) を作る。標準ライブラリだけで動く。

使い方: python3 tools/make_icon.py   (xviewer/icons/ に書き出す)

図形は 256 x 256 の座標で定義し、SVG と PNG の両方を同じ定義から作る。
PNG は 4 x 4 のスーパーサンプリングで縁を滑らかにする。
"""

from __future__ import annotations

import os
import struct
import zlib

# (x0, y0, x1, y1, 角の半径, 色)。後ろのものほど上に描く。
SHAPES = [
    (16, 16, 240, 240, 44, "#2f6fb3"),   # 背景
    (52, 54, 112, 80, 8, "#ffd75e"),     # フォルダのつまみ
    (52, 68, 156, 122, 10, "#ffd75e"),   # フォルダ本体
    (72, 122, 82, 194, 0, "#ffffff"),    # ツリーの縦線
    (72, 142, 112, 152, 0, "#ffffff"),   # 枝 1
    (72, 184, 112, 194, 0, "#ffffff"),   # 枝 2
    (112, 134, 206, 160, 8, "#ffffff"),  # ファイル 1
    (112, 176, 206, 202, 8, "#ffffff"),  # ファイル 2
]
SIZES = (16, 32, 48, 64, 128, 256)
SS = 4


def _rgb(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def _inside(x: float, y: float, s) -> bool:
    x0, y0, x1, y1, r, _ = s
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def svg() -> str:
    body = "".join(
        f'  <rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="{r}" fill="{c}"/>\n'
        for x0, y0, x1, y1, r, c in SHAPES
    )
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">\n'
            + body + "</svg>\n")


def png(size: int) -> bytes:
    scale = 256 / (size * SS)
    rows = []
    for py in range(size):
        row = bytearray([0])  # フィルタ: なし
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(SS):
                y = (py * SS + sy + 0.5) * scale
                for sx in range(SS):
                    x = (px * SS + sx + 0.5) * scale
                    for s in reversed(SHAPES):
                        if _inside(x, y, s):
                            r, g, b = _rgb(s[5])
                            acc[0] += r
                            acc[1] += g
                            acc[2] += b
                            acc[3] += 1
                            break
            n = acc[3]
            if n:
                row += bytes([acc[0] // n, acc[1] // n, acc[2] // n, 255 * n // (SS * SS)])
            else:
                row += b"\0\0\0\0"
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def main() -> None:
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xviewer", "icons")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "xviewer.svg"), "w", encoding="utf-8") as f:
        f.write(svg())
    for size in SIZES:
        with open(os.path.join(out, f"xviewer-{size}.png"), "wb") as f:
            f.write(png(size))


if __name__ == "__main__":
    main()
