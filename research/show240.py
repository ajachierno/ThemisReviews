"""Summarize the 240 V relay searches: one line per unique organic ASIN, grouped by query.

  python -X utf8 show240.py search-240v.json [filter-regex]
"""
import json
import re
import sys

rows = json.load(open(sys.argv[1], encoding="utf-8"))
flt = re.compile(sys.argv[2], re.I) if len(sys.argv) > 2 else None
seen = set()
for r in rows:
    if r.get("sponsored") or not r.get("asin") or r["asin"] in seen:
        continue
    t = r.get("title") or ""
    if flt and not flt.search(t):
        continue
    seen.add(r["asin"])
    rev = re.sub(r"[^\d]", "", (r.get("reviews") or "").split(" ")[0]) or "0"
    rat = (r.get("rating") or "")[:3]
    print(f"{r['query'][:28]:28} p{r['page']} {r['asin']} {r.get('price') or '-':>8} {rat:>3} {rev:>6} | {t[:120]}")
