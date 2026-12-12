#!/usr/bin/env python3
"""Photograph four figures of the writeup for the model card.

A model card cannot run scripts, so its illustrations are still images of the
interactive figures, taken from the same code and the same data:

    python3 pqc/model_card/export_figures.py

It serves pqc/ locally, opens figure.html in a headless Chrome for each figure
and writes assets/*.png at twice the display resolution, trimmed to content.
Needs Google Chrome (or CHROME=/path/to/chrome) and Pillow.
"""
from __future__ import annotations

import functools
import http.server
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
PQC = HERE.parent
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# output name, figure module, buttons to press, window height to render in
FIGURES = [
    ("five-suites", "suites", "v4", 620),
    ("lineage", "pipeline", "", 760),
    ("pqc-by-family", "pqc", "success", 620),
    ("pqc-task-anatomy", "anatomy", "v4,ok", 620),
]


def trim(path: Path, pad: int = 24) -> None:
    im = Image.open(path).convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if box:
        x0, y0, x1, y1 = box
        im = im.crop((0, max(0, y0 - pad), im.width, min(im.height, y1 + pad)))
    im.save(path, optimize=True)


def main() -> None:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(PQC))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    out = HERE / "assets"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        for name, fig, click, height in FIGURES:
            target = out / f"{name}.png"
            url = f"http://127.0.0.1:{port}/model_card/figure.html?fig={fig}&click={click}"
            subprocess.run(
                [
                    CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                    f"--user-data-dir={profile}", "--force-device-scale-factor=2", f"--window-size=800,{height}",
                    "--virtual-time-budget=9000", f"--screenshot={target}", url,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
            )
            trim(target)
            w, h = Image.open(target).size
            print(f"{target.name}: {w}x{h}px, {target.stat().st_size // 1024} kB")
    server.shutdown()


if __name__ == "__main__":
    main()
