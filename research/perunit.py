"""Find rounded price claims that fixfigs.py can't see.

  python -X utf8 research/perunit.py [slug ...]     (default: every live page; reads only)

STALE  a multipack whose "about $X each / per plug" is more than 6% off price / pack size
CHECK  "$N more / less / cheaper" lines, printed with the page's prices for a read by hand

Prices come from the newest capture in research/refresh/, else data/pages/. Added 2026-12-22,
when a dozen of these had drifted (a $46.99 3-pack still said "about $18.50 each")."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACK = re.compile(r"(\d+)[- ]?pack", re.I)
UNIT = re.compile(r"\$(\d+(?:\.\d+)?) (?:each|apiece|per (?!month|year))", re.I)
GAP = re.compile(r"\$\d+(?:\.\d+)? (?:more|less|cheaper)", re.I)


def num(s):
    m = re.search(r"[\d,]+(?:\.\d+)?", str(s or ""))
    return float(m.group(0).replace(",", "")) if m else None


def live():
    site = json.loads((ROOT / "data/site.json").read_text(encoding="utf-8"))
    return [s["slug"] for p in site["protocols"] for s in p["subs"] if s.get("ready")]


def check(slug):
    d = json.loads((ROOT / f"data/pages/{slug}.json").read_text(encoding="utf-8"))
    ed = json.loads((ROOT / f"research/editorial/{slug}.json").read_text(encoding="utf-8"))
    files = sorted((ROOT / "research/refresh").glob(f"????-??-??-{slug}.json"))
    cap = json.loads(files[-1].read_text(encoding="utf-8")) if files else {}
    rows = d["products"] + d.get("avoid", [])
    price = {p["asin"]: num((cap.get(p["asin"]) or {}).get("price")) or p["price"] for p in rows}
    avoid = ed.get("avoid") or []
    bad = 0
    for p in ed["products"] + ([avoid] if isinstance(avoid, dict) else avoid):
        pr = price.get(p["asin"])
        pack = PACK.search(p.get("model", ""))
        for k in ("verdict", "pros", "cons", "reasons"):
            v = p.get(k) or []
            for t in [v] if isinstance(v, str) else v:
                m = UNIT.search(t)
                if m and pack and pr:
                    unit = pr / int(pack.group(1))
                    if abs(float(m.group(1)) - unit) / unit > 0.06:
                        bad += 1
                        print(f"STALE {slug} {p['asin']} {p['model']}: ${pr:.2f} is ${unit:.2f} each | {t}")
                elif GAP.search(t):
                    others = ", ".join(f"{q['model'][:20]} ${price[q['asin']]:g}" for q in rows)
                    print(f"CHECK {slug} {p['asin']} {p['model']} ${pr}: {t}\n      [{others}]")
    return bad


if __name__ == "__main__":
    n = sum(check(s) for s in (sys.argv[1:] or live()))
    print(f"{n} stale per-unit price(s)")
