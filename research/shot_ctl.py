"""Screenshot the protocol cards on the built home page to check the Controllers block.

  python shot_ctl.py docs/index.html out.png
"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

src, out = Path(sys.argv[1]).resolve(), sys.argv[2]
with sync_playwright() as pw:
    b = pw.chromium.launch()
    p = b.new_page(viewport={"width": 1280, "height": 900})
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto((sys.argv[3] if len(sys.argv) > 3 else src.as_uri()) + "#z-wave")
    p.wait_for_timeout(2500)
    info = p.eval_on_selector_all(".decide", """els => els.map(e => ({
      h: e.querySelector('h3')?.textContent,
      ctl: [...e.querySelectorAll('.ctl-list b')].map(x => x.textContent),
      href: e.querySelector('.ctl-list a')?.href,
      all: e.querySelector('.ctl-all')?.textContent}))""")
    print(json.dumps(info, indent=1, ensure_ascii=True))
    print("errors", errs)
    p.query_selector(".decide-grid").screenshot(path=out)
    b.close()
