"""Print the parts of each 240 V candidate capture that decide qualification.

  python -X utf8 peek240.py prod-240v.json [ASIN ...]
"""
import json
import re
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
asins = sys.argv[2:] or list(d)
KEY = re.compile(r"\d+\s*(v|vac|volt|a\b|amp|hp|w\b|watt)|pole|dpst|spst|dpdt|contactor|zigbee|z-?wave|matter|thread|wi-?fi|bluetooth|433|rf\b|hub|neutral|ul\b|etl", re.I)
for a in asins:
    p = d.get(a) or {}
    print("=" * 100)
    print(a, "|", (p.get("title") or "NO TITLE")[:200])
    print("  price", p.get("price"), "| rating", p.get("rating"), "| reviews", p.get("reviews"), "| bought", p.get("bought"))
    print("  avail", (p.get("availability") or "")[:60], "| seller", p.get("seller"), "| first", p.get("first_available"))
    for b in p.get("bullets", []):
        if KEY.search(b):
            print("  -", b[:400])
    for k, v in (p.get("specs") or {}).items():
        if KEY.search(k + " " + v) or re.search(r"brand|model|voltage|amperage|current|connectivity|protocol", k, re.I):
            print(f"  * {k}: {v[:120]}")
