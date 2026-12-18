"""Capture still images of the 3D protocol map (Z-Wave view) for the loading placeholder."""
import io
import sys
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

url, out = sys.argv[1], Path(sys.argv[2])
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-webgl"])
    for name, vp, scale in [("wide", {"width": 1440, "height": 1000}, 1.5), ("tall", {"width": 390, "height": 844}, 2)]:
        p = b.new_page(viewport=vp, device_scale_factor=scale, reduced_motion="reduce")
        p.goto(url)
        p.wait_for_timeout(800)
        p.locator(".pmap").scroll_into_view_if_needed()
        p.wait_for_function("document.querySelector('.pmap-stage')?.className.includes('ready')", timeout=30000)
        p.wait_for_timeout(7000)  # camera settles, links and packets drawn
        p.add_style_tag(content=".pmap-info,.pmap-hint,.pmap-labels,.pmap-pick{visibility:hidden!important}")
        p.wait_for_timeout(300)
        png = p.locator(".pmap-stage canvas").screenshot()
        img = Image.open(io.BytesIO(png)).convert("RGB")
        dest = out / f"poster-{name}.webp"
        img.save(dest, "WEBP", quality=78, method=6)
        print(name, img.size, dest.stat().st_size // 1024, "KB")
        p.close()
    b.close()
