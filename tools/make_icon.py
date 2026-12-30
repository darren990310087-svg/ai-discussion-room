"""產生 app 圖示 app/icon.ico：用 Edge 無介面模式把 app/ui/icon.svg 算成多種尺寸的 PNG，再包成 .ico。
不需要第三方套件；找不到 Edge 或轉換失敗時保留原本的 icon.ico。"""
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SVG = os.path.join(ROOT, "app", "ui", "icon.svg")
OUT = os.path.join(ROOT, "app", "icon.ico")
SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 128, 256)   # 含 125% / 150% 縮放用的尺寸，才不會被放大變糊
PNG_OUT = (32, 48, 96, 256)   # 給畫面視窗 / 工作列用的高解析度圖示


def find_edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    return None


def render(edge, svg_text, size, work):
    html = os.path.join(work, f"i{size}.html")
    png = os.path.join(work, f"i{size}.png")
    with open(html, "w", encoding="utf-8") as f:
        f.write("<!doctype html><style>html,body{margin:0;background:transparent;overflow:hidden}"
                f"svg{{width:{size}px;height:{size}px;display:block}}</style>{svg_text}")
    subprocess.run([edge, "--headless=new", "--do-not-de-elevate", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    "--default-background-color=00000000", f"--window-size={size},{size}",
                    f"--user-data-dir={os.path.join(work, 'profile')}", f"--screenshot={png}",
                    "file:///" + html.replace("\\", "/")], capture_output=True, timeout=60)
    with open(png, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("not a png")
    w, h = struct.unpack(">II", data[16:24])
    if (w, h) != (size, size):
        raise RuntimeError(f"size {w}x{h} != {size}")
    return data


def main():
    edge = find_edge()
    if not edge:
        print("Edge not found, keeping existing icon")
        return
    with open(SVG, encoding="utf-8") as f:
        svg_text = f.read()
    work = tempfile.mkdtemp(prefix="icon_")
    try:
        pngs = [(s, render(edge, svg_text, s, work)) for s in SIZES]
    except Exception as e:   # 轉換失敗就保留舊圖示，不讓打包失敗
        print("icon render failed, keeping existing icon:", e)
        return
    head = struct.pack("<HHH", 0, 1, len(pngs))
    off, dirs, blobs = 6 + 16 * len(pngs), b"", b""
    for s, data in pngs:
        dirs += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), off)
        blobs += data
        off += len(data)
    with open(OUT, "wb") as f:
        f.write(head + dirs + blobs)
    for s, data in pngs:
        if s in PNG_OUT:
            with open(os.path.join(ROOT, "app", "ui", f"icon-{s}.png"), "wb") as f:
                f.write(data)
    print("wrote", OUT, [s for s, _ in pngs])


if __name__ == "__main__":
    sys.exit(main())
