"""One place to load scraped Amazon listings.

Base captures (prod-all.json, prod-hubs.json, prod-b9b.json) load first, then every refresh
capture in research/refresh/ in filename order (YYYY-MM-DD-<slug>.json), so the newest
successful read of a listing wins. Entries without a title (failed or dead pages) never
overwrite good data; refresh.py reports those separately.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent
BASE = ("prod-all.json", "prod-hubs.json", "prod-b9b.json", "prod-b10a.json", "prod-b10b.json", "prod-b11a.json", "prod-b11b.json", "prod-b12a.json", "prod-b12b.json", "prod-glassbreak.json", "prod-240v.json", "prod-fireplace.json")
REFRESH_DIR = HERE / "refresh"


def load_scrape():
    out = {}
    files = [HERE / f for f in BASE] + sorted(REFRESH_DIR.glob("*.json"))
    for f in files:
        if f.exists():
            out.update({k: v for k, v in json.loads(f.read_text(encoding="utf-8")).items() if v.get("title")})
    return out


def load_first_available():
    """{asin: "YYYY-MM-DD"}: the earliest Amazon "Date First Available" seen for each listing in any
    capture (the first_available field, or the specs row). The score uses it to judge review volume
    against how long a listing has been collecting reviews."""
    import datetime
    out = {}
    files = [HERE / f for f in BASE] + sorted(REFRESH_DIR.glob("*.json"))
    for f in files:
        if not f.exists():
            continue
        for asin, v in json.loads(f.read_text(encoding="utf-8")).items():
            raw = (v.get("first_available") or (v.get("specs") or {}).get("Date First Available") or "").strip()
            if not raw:
                continue
            try:
                d = datetime.datetime.strptime(raw, "%B %d, %Y").date().isoformat()
            except ValueError:
                continue
            if asin not in out or d < out[asin]:
                out[asin] = d
    return out
