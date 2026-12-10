"""Home page (React app in home/), rebuilt from this build's own data on every build.py run.

build.py calls build() at the end of main(), after the review pages, their JSON twins,
docs/index.json, the price tracker and the classic home (docs/index-classic.html) are written:

1. Writes home/src/data/*.json from the local build, never from the live site:
   themis.json      pages, picks, prices and price drops (docs/<slug>.json, docs/price-history.json)
   home.json        text sections (systems, protocols, glance table, footer links), read from the
                    classic home with Playwright (home/extract_home.js)
   live-params.json the ?system= / ?protocol= / ?without= values the review pages read
   site-live.json   holiday link windows and header themes (seasonal.json, via build.py's own
                    helpers), the Best of 2026 reveal date, request endpoint, "Last updated"
2. Copies home/ to a build folder outside OneDrive (node_modules must not sync), runs `npm ci`
   when package-lock.json changes, then `npm run build` (Vite single file + prerendered HTML).
3. Adds the Cloudflare beacon and writes docs/index.html.

If any step fails it prints a WARNING and keeps the last good docs/index.html. Only when no React
home has ever been written does docs/index.html fall back to the classic page. Set
THEMIS_HOME_SKIP=1 to skip the React step for a quick build (the existing home page stays).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
HOME = ROOT / "home"
HDATA = HOME / "src" / "data"
OUT = ROOT / "docs"
MARK = "<!-- themis-home: react -->"
WORK = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "themis-home-build"
PROTO_PARAM = {"Z-Wave": "z-wave", "Zigbee": "zigbee", "Wi-Fi": "wifi", "Bluetooth": "bluetooth", "Thread": "thread",
               "Matter": "matter", "Lutron Clear Connect": "lutron-clear-connect", "433 MHz RF": "433-mhz-rf"}


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write(name, obj):
    HDATA.mkdir(parents=True, exist_ok=True)
    (HDATA / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# --------------------------------------------------------------------------- data
def snapshot():
    """Pages and picks from the JSON twins this build just wrote."""
    idx = _load(OUT / "index.json")
    pages = []
    for p in idx["pages"]:
        j = _load(OUT / f"{p['slug']}.json")
        prods = j.get("products", [])
        changes = j.get("changes") or []
        # Only the fields the home page reads: the full titles and verdicts stay on the ranking pages.
        keep = ("asin", "brand", "model", "price", "rating", "reviews_count", "score", "awards",
                "works_with", "works_without", "bought_last_month", "image")
        pages.append({
            "slug": j["slug"], "title": j["title"], "url": j.get("page_url"), "protocol": j["protocol"]["name"],
            "type": j["product_type"], "updated": j.get("updated"), "data_captured": j.get("data_captured"),
            "count": len(prods), "weights": (j.get("scoring") or {}).get("weights"),
            "top": [{k: x.get(k) for k in keep} for x in prods[:3]],
            "all": [{k: x.get(k) for k in ("asin", "brand", "model", "price", "score",
                                           "works_with", "works_without", "image")} for x in prods],
            "change": changes[0] if changes else None,
        })
    return {"captured": max(p["data_captured"] or "" for p in pages), "protocols": idx["protocols"], "pages": pages}


AMZ_IMG = re.compile(r"^https://m\.media-amazon\.com/images/I/([^./]+)\._[^/]*\.jpg$")


def _short_images(snap):
    """Amazon image URLs become their image id; data.ts rebuilds them at the size the page shows."""
    def fix(x):
        m = AMZ_IMG.match(x.get("image") or "")
        if m:
            x["image"] = m.group(1)
    for pg in snap["pages"]:
        for x in pg["top"] + pg["all"]:
            fix(x)
    for d in snap.get("drops", []):
        fix(d)
    return snap


PACK_SYSTEMS = ["Home Assistant", "Apple Home", "Google Home", "Amazon Alexa", "SmartThings",
                "Hubitat Elevation", "Homey Pro"]
PACK_WITHOUT = ["neutral_wire", "hub", "subscription"]


def _pack(snap):
    """Shrink the home page data for phones. Each product becomes a short array instead of an object
    with repeated keys, the systems and "works without" flags become bit masks, and the top picks
    point at their row in "all" instead of repeating it. data.ts unpacks it into the same shape."""
    def mask(names, order):
        if names is None:
            return -1
        return sum(1 << i for i, n in enumerate(order) if n in names)

    for pg in snap["pages"]:
        if any(s not in PACK_SYSTEMS for x in pg["all"] for s in (x.get("works_with") or [])):
            raise RuntimeError(f"{pg['slug']}: works_with has a system missing from PACK_SYSTEMS")
        pos = {x["asin"]: i for i, x in enumerate(pg["all"])}
        rows = []
        for x in pg["all"]:
            wo = x.get("works_without")
            rows.append([x["asin"], x["brand"], x["model"], x["price"], x["score"],
                         mask(x.get("works_with"), PACK_SYSTEMS),
                         -1 if wo is None else mask([k for k, v in wo.items() if v], PACK_WITHOUT),
                         x["image"]])
        top = []
        for t in pg["top"]:
            if t["asin"] not in pos:
                raise RuntimeError(f"{pg['slug']}: top pick {t['asin']} is not in all")
            top.append([pos[t["asin"]], t.get("rating"), t.get("reviews_count"), t.get("awards"),
                        t.get("bought_last_month")])
        pg["all"], pg["top"] = rows, top
    snap["pack"] = {"systems": PACK_SYSTEMS, "without": PACK_WITHOUT}
    return snap


def add_drops(snap):
    """Price drops against the USUAL price: the price charged on the most checks in the last 30 days
    (ties go to the lower price), never a midpoint that was never charged (FTC 16 CFR 233.1). The usual
    price needs 3+ checks; "lowest" means strictly below every earlier price; top half of the ranking
    only; at most 2 per brand."""
    hist = _load(OUT / "price-history.json")["listings"]
    ranked = {}
    for pg in snap["pages"]:
        for i, t in enumerate(sorted(pg["all"], key=lambda x: -(x["score"] or 0))):
            ranked.setdefault(t["asin"], (pg, i + 1, t))
    dated = [x["prices"][-1]["date"] for x in hist.values() if x["prices"]]
    latest = max(dated)
    start = (date.fromisoformat(latest) - timedelta(days=30)).isoformat()
    drops = []
    for asin, l in hist.items():
        ps = l["prices"]
        if asin not in ranked or len(ps) < 4 or ps[-1]["date"] < latest:
            continue
        prior = [x["usd"] for x in ps[:-1] if x["date"] >= start]
        if len(prior) < 3:
            continue
        typical, held = min(Counter(prior).items(), key=lambda kv: (-kv[1], kv[0]))
        now = ps[-1]["usd"]
        if held < 3 or not typical:
            continue
        pct = round((typical - now) / typical * 100)
        if pct < 5 or now < 10:
            continue
        pg, rank, t = ranked[asin]
        if rank > (len(pg["all"]) + 1) // 2:
            continue
        drops.append({"asin": asin, "brand": t["brand"], "model": t["model"], "page": pg["slug"], "was": round(typical, 2),
                      "now": now, "pct": pct, "image": t["image"], "date": ps[-1]["date"], "rank": rank, "of": len(pg["all"]),
                      "awards": t.get("awards") or [], "lowest": now < min(x["usd"] for x in ps[:-1]), "held": held})
    drops.sort(key=lambda d: -d["pct"])
    per, kept = Counter(), []
    for d in drops:
        if per[d["brand"].lower()] < 2:
            kept.append(d)
            per[d["brand"].lower()] += 1
    snap["drops"] = kept[:12]
    snap["drop_window"] = {"from": start, "to": latest}
    return len(drops)


def live_params(site, b):
    families = {}
    for _fam, _title, slug, members in b.family_index(site):
        for _proto, sub in members:
            families[_load(OUT / f"{sub['slug']}.json")["product_type"]] = slug
    without = {}
    for f in [OUT / f"{p['slug']}.html" for p in _load(OUT / "index.json")["pages"]] + [OUT / f"{s}.html" for s in sorted(set(families.values()))]:
        if f.exists():
            without[f.stem] = sorted(set(re.findall(r'name="[tf]-wo" value="([a-z]+)"', f.read_text(encoding="utf-8"))))
    return {"families": families, "protocols": PROTO_PARAM, "without": without}


def site_live(site, b):
    """Holiday link windows and header themes from build.py's own helpers, so the new home follows
    seasonal.json exactly like the classic one did."""
    strip = [{"slug": g["slug"], "label": g.get("label") or g["title"], "holiday": False,
              "from": g.get("link_from"), "until": g.get("link_until"), "theme": None, "phase": None}
             for g in b.SEASONAL.get("gifts", []) if g.get("enabled")]
    hol = []
    today = date.today()
    for h in b.holiday_configs():
        ph = h.get("_phase_pending")
        strip.append({"slug": h["slug"], "label": h.get("label") or h["title"], "holiday": True,
                      "from": h.get("link_from"), "until": h.get("link_until"), "theme": b.holiday_theme(h),
                      "phase": ({"from": ph["from"], "label": ph.get("label") or ph.get("title") or h.get("label") or h["title"],
                                 "theme": b.holiday_theme({**h, **ph})} if ph else None)})
        if not (h.get("link_from") and h.get("link_until") and today < date.fromisoformat(h["link_until"])):
            continue
        if ph:  # split the window at the phase start, as build.py's hol_head() does
            hol.append({"from": h["link_from"], "until": ph["from"], "theme": b.holiday_theme(h), "note": h.get("logo_note", "")})
            hol.append({"from": ph["from"], "until": h["link_until"], "theme": b.holiday_theme({**h, **ph}),
                        "note": ph.get("logo_note", h.get("logo_note", ""))})
        else:
            hol.append({"from": h["link_from"], "until": h["link_until"], "theme": b.holiday_theme(h), "note": h.get("logo_note", "")})
    hol.sort(key=lambda w: w["from"])
    return {"built": b.NOW.strftime("%Y-%m-%d"), "updated": site["updated"],
            "request_endpoint": site.get("request_endpoint", ""), "strip": strip, "hol": hol,
            "hol_colors": {k: list(v) for k, v in b.HOLIDAY_LOGO.items()},
            "best_of": {"slug": b.best_of.SLUG, "reveal": b.best_of.REVEAL_DATE}}


def home_text():
    """Text sections of the classic home page build.py just wrote (docs/index-classic.html).
    Read in plain Python (home_extract.py); a browser read through Playwright is only the fallback."""
    import home_extract
    try:
        data = home_extract.extract((OUT / "index-classic.html").read_text(encoding="utf-8"))
        if data.get("systems") and all(data.get("protocols") or [None]) and data.get("glance"):
            return data
        print("  home page: the Python reader missed a section of index-classic.html; trying a browser read")
    except Exception as ex:
        print(f"  home page: the Python reader failed ({ex}); trying a browser read")
    return home_text_browser()


def home_text_browser():
    from playwright.sync_api import sync_playwright
    js = (HOME / "extract_home.js").read_text(encoding="utf-8")
    js = js[js.index("() =>"):]
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1366, "height": 900})
        pg.route(re.compile(r"^https?://"), lambda r: r.abort())  # local file only: no fonts, beacon or network
        pg.goto((OUT / "index-classic.html").resolve().as_uri(), wait_until="domcontentloaded")
        data = pg.evaluate(js)
        br.close()
    if not data.get("systems") or not any(data.get("protocols") or []):
        raise RuntimeError("could not read the systems or protocols sections from index-classic.html")
    return data


# --------------------------------------------------------------------------- build
def _npm():
    """npm on PATH, or a Node install a scheduled run's thinner PATH may miss."""
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        spots = sorted(local.glob("Microsoft/WinGet/Packages/OpenJS.NodeJS*/node-*/npm.cmd"), reverse=True)
        spots += [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs" / "npm.cmd"]
        npm = next((str(p) for p in spots if p.exists()), None)
    if not npm:
        raise RuntimeError("npm is not installed on this machine (Node.js is needed to build the home page)")
    return npm


def _run(cmd, cwd):
    env = dict(os.environ)
    env["PATH"] = str(Path(cmd[0]).parent) + os.pathsep + env.get("PATH", "")  # node beside npm
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd))} failed:\n{(r.stdout + r.stderr)[-1500:]}")
    return r.stdout


def _sync_dir(src, dest):
    """Copy src over dest, then drop files dest has that src no longer does.
    Copying over the folder instead of deleting it first avoids the Access
    denied errors Windows gives when a just-deleted folder is recreated."""
    shutil.copytree(src, dest, dirs_exist_ok=True)
    keep = {p.relative_to(src) for p in src.rglob("*")}
    for p in sorted(dest.rglob("*"), key=lambda q: len(q.parts), reverse=True):
        if p.relative_to(dest) not in keep:
            try:
                p.rmdir() if p.is_dir() else p.unlink()
            except OSError:
                pass


def compile_app():
    npm = _npm()
    WORK.mkdir(parents=True, exist_ok=True)
    for item in HOME.iterdir():
        if item.name in ("node_modules", "dist", "dist-ssr"):
            continue
        dest = WORK / item.name
        if item.is_dir():
            _sync_dir(item, dest)
        else:
            shutil.copy2(item, dest)
    lock = hashlib.sha256((HOME / "package-lock.json").read_bytes()).hexdigest()
    stamp = WORK / "node_modules" / ".lock-sha256"
    if not stamp.exists() or stamp.read_text() != lock:
        print("  home page: installing build tools (npm ci)")
        _run([npm, "ci", "--no-audit", "--no-fund"], WORK)
        stamp.write_text(lock)
    _run([npm, "run", "build"], WORK)
    return (WORK / "dist" / "index.html").read_text(encoding="utf-8")


ASSETS = "home-assets"


def publish_assets():
    """Copy the hashed scripts and CSS into docs/home-assets/. Returns the file names this build uses."""
    src = WORK / "dist" / ASSETS
    dest = OUT / ASSETS
    dest.mkdir(exist_ok=True)
    names = set()
    for f in src.iterdir():
        shutil.copy2(f, dest / f.name)
        names.add(f.name)
    if not names:
        raise RuntimeError("the build produced no files in dist/" + ASSETS)
    return names


def prune_assets(keep):
    """Drop asset files no page refers to any more (only after the new index.html is written)."""
    for f in (OUT / ASSETS).iterdir():
        if f.name not in keep:
            f.unlink()


def finish(html, site):
    cf = (site.get("cloudflare_beacon_token") or "").strip()
    if cf:
        beacon = (f'<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
                  f"data-cf-beacon='{{\"token\": \"{cf}\"}}'></script>")
        html = html.replace("</body>", beacon + "\n</body>", 1)
    if not html.lower().startswith("<!doctype html>"):
        raise RuntimeError("built page does not start with <!doctype html>")
    return html.replace("<!doctype html>", "<!doctype html>\n" + MARK, 1).replace("<!DOCTYPE html>", "<!DOCTYPE html>\n" + MARK, 1)


_LD = re.compile(r'<script type="application/ld\+json">.*?</script>', re.S)
_HEAD_META = ("description", "og:title", "og:description", "og:url", "og:image", "og:type", "og:site_name",
              "twitter:card", "twitter:title", "twitter:description", "twitter:image")


def sync_head(html, classic):
    """Structured data, title and share/description meta from build.py's own home page (so edits to
    data/site.json, e.g. same_as or the description, reach the React home on the next build)."""
    head_c = classic.split("</head>", 1)[0]
    blocks = _LD.findall(head_c)
    if not blocks:
        raise RuntimeError("index-classic.html has no JSON-LD to copy")
    head, rest = html.split("</head>", 1)
    if not _LD.search(head):
        raise RuntimeError("built page has no JSON-LD block to replace")
    first = True

    def swap(_m):
        nonlocal first
        out = "\n".join(blocks) if first else ""
        first = False
        return out
    head = _LD.sub(swap, head)
    t = re.search(r"<title>.*?</title>", head_c, re.S)
    if t:
        head = re.sub(r"<title>.*?</title>", lambda _m: t.group(0), head, count=1, flags=re.S)
    for key in _HEAD_META:
        attr = "property" if key.startswith("og:") else "name"
        pat = rf'<meta {attr}="{re.escape(key)}" content="[^"]*"\s*/?>'
        c = re.search(pat, head_c)
        if c and re.search(pat, head):
            head = re.sub(pat, lambda _m: c.group(0), head, count=1)
    return head + "</head>" + rest


def build(site, b, classic_html):
    """Write docs/index.html from the React app. Returns True when the new page was written."""
    index = OUT / "index.html"
    have_react = index.exists() and MARK in index.read_text(encoding="utf-8", errors="replace")[:200]
    if os.environ.get("THEMIS_HOME_SKIP") == "1":
        print("  home page: THEMIS_HOME_SKIP=1, kept the existing docs/index.html")
        if not have_react:
            index.write_text(classic_html, encoding="utf-8")
        return False
    try:
        snap = snapshot()
        n = add_drops(snap)
        _write("themis.json", _pack(_short_images(snap)))
        _write("home.json", home_text())
        _write("live-params.json", live_params(site, b))
        _write("site-live.json", site_live(site, b))
        html = sync_head(finish(compile_app(), site), classic_html)
        used = publish_assets()
        missing = [n for n in used if n.endswith((".js", ".css")) and n not in html and not any(n in (WORK / "dist" / ASSETS / m).read_text(encoding="utf-8", errors="replace") for m in used if m.endswith(".js"))]
        if missing:
            raise RuntimeError(f"built page does not reference {missing}")
        index.write_text(html, encoding="utf-8")
        prune_assets(used)
        print(f"Built home page (React): {len(snap['pages'])} rankings, {len(snap['drops'])} of {n} price drops shown, "
              f"prices to {snap['captured']}")
        return True
    except Exception as ex:  # never break the site build over the home page
        print(f"  WARNING: home page (React) not rebuilt: {ex}")
        if have_react:
            print("  WARNING: docs/index.html still holds the last good React home; its prices are from that build. Fix and rebuild.")
        else:
            index.write_text(classic_html, encoding="utf-8")
            print("  WARNING: no React home existed yet, so docs/index.html is the classic home page.")
        return False
