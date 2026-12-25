#!/usr/bin/env python3
"""Generate all derived icon assets from assets/icon-master.jpg at build time.

The raster master is full-bleed square art, so it is embedded as-is (no
background, no padding) in a wrapper SVG that the existing renderers can
resize.

Outputs:
  assets/icon0.png                        PS5 homescreen icon (512x512)
  assets/icon.ico                         Windows .exe icon (16-256px)

Rendering: rsvg-convert when available (installed in the ps5-webkit-autoloader-sdk
docker image), qlmanage as the built-in macOS fallback. Run via `make icons`.
"""
import base64
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MASTER = os.path.join(ROOT, "assets", "icon-master.jpg")
ICON0 = os.path.join(ROOT, "assets", "icon0.png")
ICON_ICO = os.path.join(ROOT, "assets", "icon.ico")

VIEWBOX = 1024
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def build_wrapper_svg(master_path):
    """Full-bleed square wrapper SVG around the raster master."""
    ext = os.path.splitext(master_path)[1].lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(ext)
    if not mime:
        sys.exit(f"Error: unsupported master icon type: {master_path}")
    with open(master_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {vb} {vb}">\n'
        '  <image width="{vb}" height="{vb}" preserveAspectRatio="xMidYMid slice" '
        'href="data:{mime};base64,{b64}" xlink:href="data:{mime};base64,{b64}"/>\n'
        "</svg>\n"
    ).format(vb=VIEWBOX, mime=mime, b64=b64)


def rsvg_render(svg_path, size):
    """Render the SVG to PNG bytes at the given size via rsvg-convert."""
    return subprocess.run(
        ["rsvg-convert", "-w", str(size), "-h", str(size), svg_path],
        check=True,
        capture_output=True,
    ).stdout


def ql_render(svg_path, size):
    """Render via QuickLook; use a unique temp filename to dodge its cache."""
    tmpdir = tempfile.mkdtemp(prefix="wkal-icon-")
    tmp_svg = os.path.join(tmpdir, os.urandom(4).hex() + ".svg")
    shutil.copyfile(svg_path, tmp_svg)
    subprocess.run(["qlmanage", "-t", "-s", str(size), "-o", tmpdir, tmp_svg],
                   check=True, capture_output=True)
    rendered = os.path.join(tmpdir, os.path.basename(tmp_svg) + ".png")
    with open(rendered, "rb") as f:
        return f.read()


def find_renderer():
    if shutil.which("rsvg-convert"):
        return rsvg_render
    if sys.platform == "darwin" and shutil.which("qlmanage"):
        return ql_render
    sys.exit(
        "Error: no SVG renderer found.\n"
        "  Run the build inside the ps5-webkit-autoloader-sdk docker image "
        "(has rsvg-convert),\n"
        "  or use macOS where qlmanage is available."
    )


def build_ico(pngs):
    """Assemble PNG blobs into a Windows .ico (Vista+ PNG-in-ICO format)."""
    header = struct.pack("<HHH", 0, 1, len(pngs))
    entries = b""
    offset = 6 + 16 * len(pngs)
    for size, data in pngs:
        w = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return header + entries + b"".join(data for _, data in pngs)


def main():
    wrapper = build_wrapper_svg(MASTER)
    render = find_renderer()

    with tempfile.TemporaryDirectory(prefix="wkal-icon-") as tmp:
        wrapper_path = os.path.join(tmp, "icon-bg.svg")
        with open(wrapper_path, "w") as f:
            f.write(wrapper)

        # PS5 homescreen icon (512x512) and Windows .exe icon (16-256px)
        with open(ICON0, "wb") as f:
            f.write(render(wrapper_path, 512))
        pngs = [(size, render(wrapper_path, size)) for size in ICO_SIZES]
        with open(ICON_ICO, "wb") as f:
            f.write(build_ico(pngs))

    print("Generated icon assets from assets/icon-master.jpg:")
    for path in (ICON0, ICON_ICO):
        print(f"  {os.path.relpath(path, ROOT)} ({os.path.getsize(path)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
