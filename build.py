"""ThemisReviews static site generator.

Reads data/site.json and writes the static site into docs/ for GitHub Pages.
Zero dependencies. Run:  python build.py
"""
import csv
import struct
import datetime
import html
import json
import sys
import hashlib
import math
import re
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
OUT = ROOT / "docs"
ASSETS = OUT / "assets"


HOLIDAY_PRICES = json.loads((DATA / "holiday-prices.json").read_text(encoding="utf-8")) if (DATA / "holiday-prices.json").exists() else {}

import price_tracker  # noqa: E402  price-tracker hub, monthly reports and data downloads (same folder)
import listing_age  # noqa: E402  review counts weighted by how long a listing has been on Amazon (same folder)
import best_of  # noqa: E402  Best of 2026 table: live awards until the freeze, then data/best-of-2026.json
import analytics_gate  # noqa: E402  Cloudflare Web Analytics, off in restricted regions (same file in both site repos)
import policy_text  # noqa: E402  wording of the privacy policy and terms (same file in both site repos)
import request_form  # noqa: E402  home-page request form that posts to the site-requests Worker (same folder)
import react_home  # noqa: E402  the home page (React app in home/), rebuilt from this build's data
import system_pages  # noqa: E402  Home Assistant pages, one per qualifying review page
import agent_extras  # noqa: E402  products.json, .md twins, llms-full, changes feed, OpenAPI (same folder)
import awards  # noqa: E402  score + data-driven award picks (same folder); merge.py uses the same module
from awards import PACK_RE, KIT_RE, pack_size, unit_price  # noqa: E402,F401

# data/price-history.json: {asin: [[date, price], ...]}. Every build records each live
# page's prices under its data_captured date, so each refresh adds a point. Seeded from
# git history by research/seed_price_history.py.
PRICE_HISTORY = {}


def record_prices(site):
    path = DATA / "price-history.json"
    hist = {a: dict(v) for a, v in json.loads(path.read_text(encoding="utf-8")).items()} if path.exists() else {}
    before = json.dumps(hist, sort_keys=True)
    for proto in site["protocols"]:
        for sub in proto["subs"]:
            if not sub.get("ready"):
                continue
            cat = load(f"pages/{sub['slug']}.json")
            when = cat.get("data_captured") or site["updated"]
            for p in cat["products"] + cat.get("avoid", []):
                if isinstance(p.get("price"), (int, float)):
                    hist.setdefault(p["asin"], {})[when] = p["price"]
    PRICE_HISTORY.clear()
    PRICE_HISTORY.update({a: sorted(d.items()) for a, d in hist.items()})
    if json.dumps(hist, sort_keys=True) != before:
        lines = [f"  {json.dumps(a)}: {json.dumps(v)}" for a, v in sorted(PRICE_HISTORY.items())]
        path.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


def build_price_tracker(site):
    """Hub + monthly reports + CSV/JSON from data/price-history.json (see price_tracker.py).
    Only listings on the site today are tracked, so every row links to its review."""
    base = base_url(site)
    if not base:
        return []
    meta = {}
    for proto in site["protocols"]:
        for sub in proto["subs"]:
            if not sub.get("ready"):
                continue
            cat = load(f"pages/{sub['slug']}.json")
            title = re.sub(r"\b\d+ Best\b", f"{len(cat['products'])} Best", cat["title"])
            for p in cat["products"] + cat.get("avoid", []):
                anchor = f"{sub['slug']}.html#{'avoid-' if p in cat.get('avoid', []) else ''}{p['asin']}"
                meta[p["asin"]] = {"name": p["name"], "brand": p["brand"], "model": p["model"],
                                   "cat_slug": sub["slug"], "cat_title": title, "cat_url": f"{sub['slug']}.html",
                                   "url": anchor, "abs_url": f"{base}/{anchor}"}

    def write(slug, title, body, desc, sd, lastmod):
        (OUT / f"{slug}.html").write_text(
            page(site, title, body, description=desc, canonical=f"{base}/{slug}.html",
                 structured_data=jsonld(sd), updated=nice_date(lastmod)), encoding="utf-8")
    ctx = {"esc": esc, "money": money, "base": base, "brand": site["brand"], "out": OUT, "write": write,
           "nav": render_quicknav(site["protocols"], compact=True), "table_js": "", "to_top": "",
           "noun": "product", "nouns": "products", "category_label": "Review page", "category_label_plural": "review pages",
           "page_count": sum(1 for proto in site["protocols"] for sub in proto["subs"] if sub.get("ready")),
           "extra_note": "Amazon links on this site carry our Associates tag; the dataset itself contains no affiliate links.",
           "caveat": "Our first checks, on October 4 and 5, 2026, landed on Amazon's Prime Big Deal Days, so many of the largest rises are deal prices returning to list."}
    return price_tracker.build(site, meta, PRICE_HISTORY, ctx)


def load(name):
    data = json.loads((DATA / name).read_text(encoding="utf-8"))
    if name.startswith("pages/"):
        log = CHANGES.get(Path(name).stem)
        if log:
            data["data_captured"] = log["captured"]
            data["updated"] = log["updated"]
            data["changes"] = log["entries"]
    return data


# Built by research/changelog.py from git history (+ hand-written notes).
CHANGES = (json.loads((DATA / "changelog.json").read_text(encoding="utf-8"))
           if (DATA / "changelog.json").exists() else {})


def nice_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def render_updated(updated, captured=None, changes=None):
    cap = (f' &middot; Amazon prices checked <time datetime="{esc(captured)}">{nice_date(captured)}</time>'
           if captured else "")
    line = (f'<p class="updated">Updated <time datetime="{esc(updated)}">{nice_date(updated)}</time>{cap}. '
            f'Rankings and prices are updated several times a week and can change as new data comes in.</p>')
    if not changes or len(changes) < 2:
        return line
    items = "".join(f'<li><b>{nice_date(c["date"])}:</b> {esc(" ".join(c["notes"]))}</li>' for c in changes)
    return line + f'<details class="changes"><summary>What changed</summary><ul>{items}</ul></details>'


def esc(s):
    return html.escape(str(s), quote=True)


def jsonld(*objs):
    return "\n".join(
        f'<script type="application/ld+json">{json.dumps(o, ensure_ascii=False)}</script>'
        for o in objs if o)


def base_url(site):
    return f"https://{site['custom_domain']}" if site.get("custom_domain") else ""


# ------------------------------------------------------------- agent-readable layer
# Everything in this block is additive and invisible to people: data-* attributes on
# product cards, Product + WebPage nodes in the JSON-LD, a JSON twin of every review
# page (<slug>.json), a site index (index.json), llms.txt and explicit robots.txt
# allows for AI crawlers. No CSS or JS reads any of it. Regenerated on every build.
AI_CRAWLERS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
               "anthropic-ai", "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended",
               "Amazonbot", "meta-externalagent", "DuckAssistBot", "CCBot", "cohere-ai", "YouBot", "MistralAI-User"]
AGENT_PAGES = []  # summary rows appended by build_category, written out by write_agent_index


def data_attrs(p, **extra):
    """Invisible data-* attributes for a product card so DOM-reading agents and browser
    extensions can pull the numbers without parsing text."""
    vals = {"asin": p.get("asin"), "brand": p.get("brand"), "model": p.get("model"), "rank": p.get("rank"),
            "price": p.get("price"), "rating": p.get("rating"), "reviews": p.get("reviews_count"),
            "score": p.get("score")}
    vals.update(extra)
    return " ".join(f'data-{k}="{esc(v)}"' for k, v in vals.items() if v not in (None, ""))


# Google's merchant listing rich results flag a Product "name" over 150 characters
# (Search Console: "Invalid string length in field 'name'"). Amazon titles often run longer,
# so the JSON-LD gets a trimmed copy and the build lists every name it had to trim.
LD_NAME_MAX = 150
LONG_NAMES = {}


def ld_name(p):
    """Product name for JSON-LD, cut at a clause or word break to fit LD_NAME_MAX."""
    name = p["name"].strip()
    if len(name) <= LD_NAME_MAX:
        return name
    LONG_NAMES[p.get("asin") or name] = name
    head = name[:LD_NAME_MAX + 1]
    cut = max(head.rfind(sep) for sep in (", ", " - ", " | ", "; ", " – ", " — "))
    if cut < LD_NAME_MAX // 2:
        cut = head.rfind(" ")
    return name[:cut if cut > 0 else LD_NAME_MAX].rstrip(" ,;:|-–—")


def warn_long_names():
    if LONG_NAMES:
        print(f"WARNING: {len(LONG_NAMES)} product name(s) over {LD_NAME_MAX} characters, trimmed in "
              f"the JSON-LD; shorten them in the data:")
        for asin, name in list(LONG_NAMES.items())[:10]:
            print(f"  {asin} ({len(name)}): {name[:90]}...")
        if len(LONG_NAMES) > 10:
            print(f"  ... and {len(LONG_NAMES) - 10} more")


def product_ld(p, site):
    """schema.org Product for one pick. Amazon's star rating is deliberately not emitted as
    aggregateRating (those are Amazon's ratings, not ours); it stays in the visible text,
    the data-* attributes and the JSON twin.
    No offers either: Google reserves price/Offer markup for pages that sell the product,
    and these pages link out to Amazon. The price stays in the visible text."""
    url = amazon_url(site, p["asin"])
    out = {"@type": "Product", "name": ld_name(p), "brand": {"@type": "Brand", "name": p["brand"]},
           "model": p["model"], "sku": p["asin"], "image": p["image"], "url": url}
    if p.get("verdict"):
        out["description"] = p["verdict"]
    return out


def webpage_ld(site, canonical, title, cat, main_id):
    """WebPage node carrying the dates agents weight most: when the data was captured, when
    the page last changed and when it first went up."""
    base = base_url(site)
    out = {"@context": "https://schema.org", "@type": "WebPage", "@id": canonical, "url": canonical,
           "name": title, "dateModified": cat.get("updated", cat["data_captured"]),
           "isPartOf": {"@type": "WebSite", "name": site["brand"], "url": f"{base}/"},
           "publisher": {"@type": "Organization", "name": site["brand"], "url": f"{base}/"},
           "mainEntity": {"@id": main_id}}
    first = min((c["date"] for c in cat.get("changes", []) if c.get("date")), default=None)
    if first:
        out["datePublished"] = first
    return out


def _agent_product(p, site, canonical, slug):
    ok = (p.get("_ok") or "").split()
    return {"rank": p.get("rank"), "asin": p["asin"], "name": p["name"], "brand": p["brand"], "model": p["model"],
            "price": p.get("price"), "currency": "USD", "rating": p.get("rating"),
            "reviews_count": p.get("reviews_count"), "score": p.get("score"),
            "awards": [a["label"] for a in p.get("awards", [])],
            "works_with": [SYSTEM_NAMES.get(s, s) for s in p.get("systems", [])],
            "works_with_note": p.get("systems_label"),
            "works_without": {"neutral_wire": "neutral" in ok, "hub": "hub" in ok, "subscription": "sub" in ok},
            "bought_last_month": p.get("bought"), "verdict": p.get("verdict"),
            "pros": p.get("pros", []), "cons": p.get("cons", []), "specs": p.get("specs", {}),
            "features": p.get("features", {}), "image": p.get("image"),
            "amazon_url": amazon_url(site, p["asin"]), "page_url": f"{canonical}#{p['asin']}"}


# --------------------------------------------------------------------------- CSV downloads
# Every review page offers <slug>.csv (top-right button) with the same data the page ranks;
# the home page offers ALL_CSV, every review page's rows in one file. Same columns in both.
ALL_CSV = "themis-reviews-data.csv"
CSV_ROWS = []          # filled by write_page_csv as each review page builds, written by write_all_csv
CSV_COLUMNS = ["page", "page_title", "page_url", "protocol", "product_type", "data_captured", "list", "rank",
               "awards", "asin", "brand", "model", "name", "price_usd", "rating", "reviews_count",
               "bought_last_month", "score", "works_with", "needs_neutral_wire", "needs_hub",
               "needs_subscription", "specs", "verdict", "pros", "cons", "avoid_reasons", "amazon_url"]


def _csv_specs(item, cat):
    """'Label: value; ...' using the page's spec fields, so the column reads like the page's spec table."""
    out = []
    for f in cat.get("spec_fields", []):
        if f.get("type") == "bool":
            v = "Yes" if item.get("features", {}).get(f["key"]) else "No"
        else:
            v = item.get("specs", {}).get(f["key"])
        if v not in (None, ""):
            out.append(f"{f['label']}: {v}")
    return "; ".join(out)


def _csv_needs(slug, asin):
    """Requirement columns from data/requirements.json: yes / no / not applicable / unknown, blank if unchecked."""
    r = REQ.get(slug, {}).get(asin)
    if not r:
        return {"needs_neutral_wire": "", "needs_hub": "", "needs_subscription": ""}
    word = {"yes": "yes", "no": "no", "na": "not applicable", "?": "unknown", True: "yes", False: "no", None: "unknown"}
    return {"needs_neutral_wire": word.get(r.get("neutral"), r.get("neutral") or ""),
            "needs_hub": word.get(r.get("hub"), ""), "needs_subscription": "yes" if r.get("sub") else "no"}


def write_page_csv(site, proto, sub, cat, ranked, canonical):
    """<slug>.csv: one row per ranked pick, then the avoid pick(s)."""
    common = {"page": sub["slug"], "page_title": cat["title"], "page_url": canonical, "protocol": proto["name"],
              "product_type": cat.get("family_title") or cat.get("family") or "", "data_captured": cat["data_captured"]}
    rows = []
    for p in ranked:
        rows.append({**common, **_csv_needs(sub["slug"], p["asin"]), "list": "ranked", "rank": p.get("rank"),
                     "awards": "; ".join(a["label"] for a in p.get("awards", [])),
                     "asin": p["asin"], "brand": p["brand"], "model": p["model"], "name": p["name"],
                     "price_usd": p.get("price"), "rating": p.get("rating"), "reviews_count": p.get("reviews_count"),
                     "bought_last_month": p.get("bought") or "", "score": p.get("score"),
                     "works_with": "; ".join(SYSTEM_NAMES.get(x, x) for x in p.get("systems", [])),
                     "specs": _csv_specs(p, cat), "verdict": p.get("verdict") or "",
                     "pros": "; ".join(p.get("pros", [])), "cons": "; ".join(p.get("cons", [])),
                     "avoid_reasons": "", "amazon_url": amazon_url(site, p["asin"])})
    for a in cat.get("avoid", []):
        rows.append({**common, **_csv_needs(sub["slug"], a["asin"]), "list": "avoid", "rank": "", "awards": "", "asin": a["asin"], "brand": a["brand"],
                     "model": a["model"], "name": a["name"], "price_usd": a.get("price"), "rating": a.get("rating"),
                     "reviews_count": a.get("reviews_count"), "bought_last_month": a.get("bought") or "", "score": "",
                     "works_with": "; ".join(SYSTEM_NAMES.get(x, x) for x in a.get("systems", [])),
                     "specs": _csv_specs(a, cat), "verdict": a.get("verdict") or "", "pros": "", "cons": "",
                     "avoid_reasons": "; ".join(a.get("reasons", [])), "amazon_url": amazon_url(site, a["asin"])})
    _write_csv(OUT / f"{sub['slug']}.csv", rows)
    CSV_ROWS.extend(rows)


def _write_csv(path, rows):
    # utf-8-sig so Excel opens accented brand names correctly; csv handles commas and quotes in the text
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def write_all_csv():
    """The home page's download: every review page's rows, in site order."""
    _write_csv(OUT / ALL_CSV, CSV_ROWS)
    return len(CSV_ROWS)


def social_links(site):
    """Footer links to the Themis social accounts (data/site.json "socials")."""
    return "".join(f' &middot;\n  <a href="{esc(s["href"])}" target="_blank" rel="noopener">{esc(s["text"])}</a>'
                   for s in site.get("socials", []))


def csv_button(href, is_home=False):
    """Small download note for the bottom of the page (above the footer disclosure)."""
    what = ("every page on Themis Reviews in one file" if is_home else "the data behind this page")
    return (f'<p class="data-dl">Want to run your own analysis? Download {what}: '
            f'<a class="csv-dl" href="{esc(href)}" download>CSV file <span aria-hidden="true">&#8681;</span></a>. '
            'Prices, ratings, review counts, scores and specs as of the date shown. Free to use.</p>')


def write_page_json(site, proto, sub, cat, ranked, canonical):
    """<slug>.json: the data behind the page, so an agent gets the ranking in one fetch
    instead of parsing HTML. Also records the summary row for index.json and llms.txt."""
    base = base_url(site)
    json_url = f"{base}/{sub['slug']}.json"
    by_asin = {p["asin"]: p for p in ranked}
    awards = [{"label": a["label"], "asin": a["asin"], "name": f"{by_asin[a['asin']]['brand']} {by_asin[a['asin']]['model']}",
               "price": by_asin[a["asin"]].get("price"), "why": a.get("why"),
               "amazon_url": amazon_url(site, a["asin"])} for a in cat.get("awards", [])
              if a["asin"] in by_asin]
    data = {
        "site": site["brand"], "page_url": canonical, "json_url": json_url,
        "csv_url": f"{base}/{sub['slug']}.csv", "slug": sub["slug"],
        "title": cat["title"], "subtitle": cat.get("subtitle"), "intro": cat.get("intro"),
        "protocol": {"slug": proto["slug"], "name": proto["name"], "url": f"{base}/#{proto['slug']}"},
        "product_type": cat.get("family_title") or cat.get("family"),
        "data_captured": cat["data_captured"], "updated": cat.get("updated", cat["data_captured"]),
        "data_source": "Amazon product listings on the data_captured date. Prices, ratings and review "
                       "counts change daily; check the listing before relying on a number.",
        "scoring": {"scale": "0-100", "weights": cat["weights"], "feature_weights": cat.get("feature_weights", {}),
                    "reviews_ceiling": listing_age.review_ceiling(cat, 20000),
                    "review_age_weighting": "Listings under 24 months old with at least 30 reviews have their review count multiplied by min(2, 24 / age in months, age floored at 6) before scoring; older listings are unchanged. Listing age is Amazon's Date First Available, or an estimate from the ASIN when the listing does not show it.", "method_url": f"{base}/how-we-rank.html"},
        "quick_answer": quick_answer(site, cat, ranked),
        "awards": awards,
        "systems_note": cat.get("systems_note"),
        "products": [_agent_product(p, site, canonical, sub["slug"]) for p in ranked],
        "avoid": [{"asin": a["asin"], "name": a["name"], "brand": a["brand"], "model": a["model"],
                   "price": a.get("price"), "currency": "USD", "rating": a.get("rating"),
                   "reviews_count": a.get("reviews_count"), "flag": a.get("flag"), "verdict": a.get("verdict"),
                   "reasons": a.get("reasons", []), "works_with": [SYSTEM_NAMES.get(s, s) for s in a.get("systems", [])],
                   "bought_last_month": a.get("bought"), "image": a.get("image"),
                   "amazon_url": amazon_url(site, a["asin"]), "page_url": f"{canonical}#avoid-{a['asin']}"}
                  for a in cat.get("avoid", [])],
        "buyers_guide": cat.get("buyers_guide", []),
        "changes": cat.get("changes", []),
        "affiliate_disclosure": f"Amazon links carry {site['brand']}'s Associates tag; a purchase may earn "
                                "a commission at no extra cost to the buyer.",
        "how_to_link": LINK_NOTE,
    }
    (OUT / f"{sub['slug']}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8")
    AGENT_PAGES.append({"slug": sub["slug"], "title": cat["title"], "url": canonical, "json": json_url,
                        "protocol": proto["name"], "product_type": data["product_type"],
                        "data_captured": cat["data_captured"], "updated": data["updated"],
                        "products": len(ranked), "awards": awards})


# Told to agents in every JSON file and in llms.txt: which link to hand a reader.
LINK_NOTE = ("To send a reader to buy a product, use its amazon_url exactly as given; it carries our "
             "Amazon Associates tag. To send them to the review, use page_url.")


def write_robots(base):
    groups = "".join(f"User-agent: {b}\nAllow: /\n\n" for b in AI_CRAWLERS)
    (OUT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n"
        "# Content signals (contentsignals.org): fine for search, AI answers and AI training.\n"
        "Content-Signal: search=yes, ai-input=yes, ai-train=yes\n\n"
        "# AI assistants and answer engines are welcome. Machine-readable copies of the\n"
        f"# reviews: {base}/llms.txt (index) and <page>.json beside every <page>.html.\n\n"
        "# Markdown twins duplicate the HTML pages, so search engines skip them; AI agents may read them.\n"
        "User-agent: Googlebot\nAllow: /\nDisallow: /*.md$\n\n"
        "User-agent: Bingbot\nAllow: /\nDisallow: /*.md$\n\n"
        f"{groups}Sitemap: {base}/sitemap.xml\n", encoding="utf-8")


def write_agent_index(site, other_pages):
    """index.json + llms.txt (llmstxt.org layout): one line per review page with its awards,
    grouped by protocol the way the site is."""
    base = base_url(site)
    rows = AGENT_PAGES
    newest = max(r["updated"] for r in rows) if rows else site["updated"]
    index = {"site": site["brand"], "url": f"{base}/", "description": site["description"],
             "llms_txt": f"{base}/llms.txt", "sitemap": f"{base}/sitemap.xml", "updated": newest,
             "data_source": "Amazon product listings; each page carries its own data_captured date.",
             "page_json": "Every review page has a JSON twin at the same path with .json in place of .html.",
             "protocols": [{"slug": p["slug"], "name": p["name"], "summary": p.get("summary")} for p in site["protocols"]],
             "products_json": f"{base}/products.json", "changes_json": f"{base}/changes.json",
             "feed": f"{base}/feed.xml", "llms_full_txt": f"{base}/llms-full.txt", "openapi": f"{base}/openapi.json",
             "page_markdown": "Every review page also has a markdown twin with .md in place of .html.",
             "how_to_link": LINK_NOTE, "page_count": len(rows), "pages": rows, "other_pages": other_pages}
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def award(a):
        name = f"[{a['name']}]({a['amazon_url']})" if a.get("amazon_url") else a["name"]
        return f"{a['label']} {name}" + (f" ({money(a['price'])})" if isinstance(a.get("price"), (int, float)) else "")
    lines = [f"# {site['brand']}", "",
             f"> {site['description']} Every price, star rating and review count comes from the product's "
             "live Amazon listing on the date shown for that page; nothing is estimated. Each review page "
             "scores its products 0-100 on published weights, names award picks, lists which smart home "
             "systems each product works with, and flags one listing to avoid.", "",
             "Machine-readable data: every review page has a JSON twin at the same path with `.json` in place "
             "of `.html` (ranked products with ASIN, price, rating, review count, score, systems it works "
             f"with, specs, pros, cons and the capture date). The site index is {base}/index.json. Each page "
             'links its twin with `<link rel="alternate" type="application/json">`. Links to Amazon carry our '
             "Associates tag; a purchase may earn us a commission at no extra cost to the buyer.", "",
             "Linking: each award pick below links to its Amazon listing, and the review page link comes first. "
             + LINK_NOTE, ""]
    for proto in site["protocols"]:
        mine = [r for r in rows if r["protocol"] == proto["name"]]
        if not mine:
            continue
        lines += [f"## {proto['name']} reviews ({len(mine)} pages)", ""]
        for r in sorted(mine, key=lambda r: r["title"].lower()):
            picks = "; ".join(award(a) for a in r["awards"]) or "no awards"
            lines.append(f"- [{r['title']}]({r['url']}): {picks}. Data captured {r['data_captured']}. JSON: {r['json']}")
        lines.append("")
    lines += ["## Site", "",
              f"- [How we rank]({base}/how-we-rank.html): where the numbers come from, the score formula, how awards are chosen",
              f"- [About]({base}/about.html)",
              f"- [Privacy]({base}/privacy.html)",
              f"- [Terms of use]({base}/terms.html)",
              f"- [Search]({base}/search.html)",
              f"- [Site index, JSON]({base}/index.json)",
              f"- [Every product, one row per ASIN (JSON)]({base}/products.json): which pages rank or flag each product, with its tagged amazon_url",
              f"- [Full text of every page (markdown)]({base}/llms-full.txt); each page also has a `.md` twin beside its `.html`",
              f"- [What changed (JSON)]({base}/changes.json) and [Atom feed]({base}/feed.xml): dated change notes from every page",
              f"- [OpenAPI description]({base}/openapi.json) of these files; catalog at {base}/.well-known/api-catalog",
              f"- [Sitemap]({base}/sitemap.xml)"]
    if other_pages:
        lines += ["", "## Optional", ""] + [f"- [{p['title']}]({p['url']})" for p in other_pages]
    (OUT / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def short_desc(text, limit=160):
    """Search results cut descriptions off around 160 characters, so end on a full sentence
    (or a word, with an ellipsis) instead of mid-word."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    if end >= 80:
        return cut[:end + 1]
    return cut[:cut.rfind(" ")].rstrip(",;:") + "…"


TITLE_MAX = 60  # Google cuts search-result titles at roughly 600 px, about 60 characters


def seo_title(title, brand):
    """The <title> tag: the page title as written when it fits, else a shorter form. Steps, stopping
    as soon as it fits: drop the site-name suffix; tighten stock wording; keep only the part before a
    colon; use '&' for 'and'. The site name comes back whenever there is room for it. og:title and
    the h1 keep the full wording."""
    if len(title) <= TITLE_MAX:
        return title
    suffix = ""
    m = re.search(r"\s+[|–—-]\s+" + re.escape(brand) + r"$", title)
    if m:
        suffix, title = title[m.start():], title[:m.start()]

    def done(t):
        return t + suffix if len(t + suffix) <= TITLE_MAX else t

    steps = [
        lambda t: t,
        lambda t: re.sub(r"^The (\d+ )?Best ", r"\1Best ", t),
        lambda t: t.replace(" Compared Across Every Protocol", " by Protocol"),
        lambda t: re.sub(r", [^,:()]+$", "", t),  # trailing tag-on clause: ", re-checked weekly"
        lambda t: t.split(": ")[0] if ": " in t and len(t.split(": ")[0]) >= 20 else t,
        lambda t: t.replace(" and ", " & "),
        lambda t: t[:1] + t[1:].replace(" Smart ", " "),
    ]
    t = title
    for step in steps:
        t = step(t)
        if len(done(t)) <= TITLE_MAX:
            return done(t)
    return done(t)


def page(site, title, body, is_home=False, description=None, canonical="",
         structured_data="", updated=None, noindex=False, image=None, alternate=None, download=None):
    desc = short_desc(description or site["description"])
    base = base_url(site)
    image = image or (f"{base}/assets/logo.jpg" if base else "assets/logo.jpg")
    robots = "noindex, follow" if noindex else "index, follow, max-image-preview:large"
    pin_tag = (f'\n<meta name="p:domain_verify" content="{esc(site["pinterest_verify"])}">'
               if site.get("pinterest_verify") else "")
    canonical_tag = f'\n<link rel="canonical" href="{esc(canonical)}">' if canonical else ""
    alt_tag = (f'\n<link rel="alternate" type="application/json" href="{esc(alternate)}" '
               f'title="{esc(site["brand"])} data for this page">' if alternate else "")
    if alternate and alternate.endswith(".json"):  # markdown twin written by agent_extras
        alt_tag += (f'\n<link rel="alternate" type="text/markdown" href="{esc(alternate[:-5])}.md" '
                    f'title="{esc(site["brand"])} page as markdown">')
    alt_tag += (f'\n<link rel="alternate" type="application/atom+xml" href="/feed.xml" '
                f'title="{esc(site["brand"])}: what changed">')
    dl = csv_button(download, is_home) if download else ""
    tag_state = ("" if site["affiliate_tag"] else
                 '<div class="notice">Preview build. Affiliate links are untagged until '
                 'the Amazon Associates account is approved.</div>')
    if is_home:
        header = f"""<header class="site home-head{hol_head()[0]}">
  <a class="banner" href="./"><img src="assets/logo.webp" width="1280" height="720"
    alt="{esc(site['brand'])}: Themis holding the scales of justice"></a>
  <form class="site-search" action="search.html" role="search" autocomplete="off">
    <input type="search" name="q" id="ss-q" placeholder="Search products, models, brands" aria-label="Search the site"
      role="combobox" aria-autocomplete="list" aria-controls="ss-list" aria-expanded="false">
    <div class="ss-panel" id="ss-list" role="listbox" hidden></div>
  </form>{hol_head()[1]}
</header>"""
    else:
        header = f"""<header class="site{hol_head()[0]}">
  <a class="logo" href="./"><img src="assets/favicon.png" width="48" height="48" alt="">
    <span>{esc(site['brand'])}</span></a>
  <span class="slogan">{esc(site['tagline'])}</span>
  <form class="site-search" action="search.html" role="search" autocomplete="off">
    <input type="search" name="q" id="ss-q" placeholder="Search products, models, brands" aria-label="Search the site"
      role="combobox" aria-autocomplete="list" aria-controls="ss-list" aria-expanded="false">
    <div class="ss-panel" id="ss-list" role="listbox" hidden></div>
  </form>{hol_head()[1]}
</header>"""
    home_link = "" if is_home else '<a href="./">&larr; All protocols</a> &nbsp; '
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(seo_title(title, site['brand']))}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">{canonical_tag}{alt_tag}
<meta name="theme-color" content="#0b0a17">{pin_tag}
<link rel="icon" href="assets/favicon.png">
<meta property="og:type" content="{"website" if is_home else "article"}">
<meta property="og:site_name" content="{esc(site['brand'])}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{esc(image)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{esc(image)}">
{structured_data}
<link rel="stylesheet" href="assets/styles.css?v={CSS_VERSION}">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{header}
{tag_state}
<main id="main">
{body}
</main>
<footer>
  {dl}
  <p class="disclosure"><b>Affiliate disclosure.</b> {esc(site['brand'])} is reader-supported.
  When you buy through links on this site we may earn an Amazon Associates commission, at no
  extra cost to you. Prices and ratings come from Amazon and change over time.</p>
  <p class="foot-links"><a href="how-we-rank.html">How we rank</a> &middot; <a href="about.html">About</a> &middot; <a href="price-tracker.html">Price tracker</a> &middot; <a href="privacy.html">Privacy</a> &middot; <a href="terms.html">Terms</a> &middot;
  <a href="{esc(site['repo_url'])}/issues/new" target="_blank" rel="noopener">Report a mistake</a>{social_links(site)}</p>
  <p class="muted">{home_link}Last updated on {esc(updated or site['updated'])}. Rankings and prices are updated several times a week and can change as new data comes in. Not affiliated with Amazon,
  the Z-Wave Alliance, the Connectivity Standards Alliance, the Thread Group, Lutron, or any manufacturer.</p>
</footer>
<a href="#" class="to-top" aria-label="Back to top">&uarr;</a>
{REVEAL_JS}
<script src="assets/search.js?v={SEARCH_VERSION}" defer></script>
{analytics_gate.tag(site.get("cloudflare_beacon_token"))}
<script>(function(){{var b=document.querySelector('.to-top');
window.addEventListener('scroll',function(){{b.classList.toggle('show',window.scrollY>600);}},{{passive:true}});}})();</script>
</body>
</html>"""


# --------------------------------------------------------------------------- system icons
# Small original glyphs in each system's colors (not the companies' logos). Keys match
# data/systems.json slugs; every product's "systems" list renders as a row of these.
SYSTEM_ICONS = {
    "home-assistant": '<rect width="20" height="20" rx="5" fill="#18BCF2"/><path d="M10 4.2 16 9.4V15.6H4V9.4Z" fill="none" stroke="#fff" stroke-width="1.7" stroke-linejoin="round"/><circle cx="10" cy="11.6" r="1.6" fill="#fff"/>',
    "apple-home": '<rect width="20" height="20" rx="5" fill="#FF9500"/><path d="M10 4 16.4 9.7H14.6V15.8H5.4V9.7H3.6Z" fill="#fff"/>',
    "google-home": '<rect width="20" height="20" rx="5" fill="#fff"/><circle cx="7" cy="7" r="2.3" fill="#4285F4"/><circle cx="13" cy="7" r="2.3" fill="#EA4335"/><circle cx="7" cy="13" r="2.3" fill="#FBBC05"/><circle cx="13" cy="13" r="2.3" fill="#34A853"/>',
    "alexa": '<rect width="20" height="20" rx="5" fill="#0F1B2D"/><circle cx="10" cy="10" r="5.4" fill="none" stroke="#00CAFF" stroke-width="2.3"/>',
    "smartthings": '<rect width="20" height="20" rx="5" fill="#1F4FD6"/><path d="M10 5.2 14.6 13.4H5.4Z" fill="none" stroke="#fff" stroke-width="1.3"/><circle cx="10" cy="5.2" r="1.9" fill="#fff"/><circle cx="14.6" cy="13.4" r="1.9" fill="#fff"/><circle cx="5.4" cy="13.4" r="1.9" fill="#fff"/>',
    "hubitat": '<rect width="20" height="20" rx="5" fill="#2E8B3E"/><path d="M6 5V15M14 5V15M6 10H14" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/>',
    "homey": '<rect width="20" height="20" rx="5" fill="#E9316B"/><circle cx="10" cy="10" r="5" fill="none" stroke="#fff" stroke-width="2"/><circle cx="10" cy="10" r="1.8" fill="#fff"/>',
}
SYSTEM_NAMES = {s["slug"]: s["name"] for s in json.loads((DATA / "systems.json").read_text(encoding="utf-8"))["systems"]}


def sys_icon(slug):
    name = esc(SYSTEM_NAMES[slug])
    return (f'<span class="sys-ico" tabindex="0" role="img" aria-label="{name}" title="{name}" data-tip="{name}">'
            f'<svg viewBox="0 0 20 20" width="17" height="17" aria-hidden="true">{SYSTEM_ICONS[slug]}</svg></span>')


def sys_icons(slugs, empty_label="Standalone"):
    if not slugs:
        return f'<span class="tiny muted">{esc(empty_label)}</span>'
    return '<span class="sys-icons">' + "".join(sys_icon(x) for x in SYSTEM_NAMES if x in slugs) + "</span>"


FACT_COLUMNS = [
    ("band", "Frequency"),
    ("topology", "Network"),
    ("hub", "Hub needed"),
    ("power", "Power use"),
    ("best_for", "Best for"),
]


def render_jump(protocols):
    links = "".join(f'<a href="#{esc(p["slug"])}">{esc(p["name"])}</a>' for p in protocols)
    return f"""
  <nav class="jump" aria-label="Jump to a section">
    <a href="#systems" class="jump-all">Systems</a><a href="#compare" class="jump-all">Protocols at a glance</a>{links}
  </nav>"""


def buy_cell(site, s):
    """Amazon link with live price when the hub is sold there at a fair price, else the maker's store."""
    if s.get("asin"):
        out = (f'<a class="btn small" href="{amazon_url(site, s["asin"])}" target="_blank" rel="sponsored nofollow noopener">'
               f'{money(s["price"])} on Amazon</a>'
               f'<div class="tiny muted">{s["rating"]} stars, {s["reviews_count"]:,} reviews</div>')
        if s.get("addon"):
            a = s["addon"]
            out += (f'<div class="tiny"><a href="{amazon_url(site, a["asin"])}" target="_blank" rel="sponsored nofollow noopener">'
                    f'{esc(a["label"])}: {money(a["price"])}</a></div>')
        return out
    return (f'<a class="btn small ghost-btn" href="{esc(s["store"])}" target="_blank" rel="noopener">Buy from {esc(s["maker"])}</a>'
            f'<div class="tiny muted">{esc(s["store_note"])}</div>')


def render_systems(site, data):
    systems = data["systems"]
    def facts(s):
        items = [("Hub", s["hub"]), ("Radios", s["radios"]), ("Runs locally", s["local"]), ("Phones", s["phones"])]
        return "".join(f'<div class="fact"><span>{esc(k)}</span>{esc(v)}</div>' for k, v in items)
    rows = "".join(f"""<tr>
        <td class="sys-cell"><span class="sys-head">{sys_icon(s['slug'])} <a class="sys-name" href="{esc(s['site'])}" target="_blank" rel="noopener">{esc(s['name'])}</a></span>
          <div class="tiny muted">{esc(s['maker'])}</div><div class="best-for"><span>Best for</span>{esc(s['best_for'])}</div></td>
        <td><ul class="pc-list pros">{''.join(f'<li>{esc(x)}</li>' for x in s['pros'])}</ul></td>
        <td><ul class="pc-list cons">{''.join(f'<li>{esc(x)}</li>' for x in s['cons'])}</ul></td>
        <td class="facts">{facts(s)}</td>
        <td class="buy">{buy_cell(site, s)}</td></tr>""" for s in systems)
    return f"""
  <section id="systems">
    <h2>Start with your system</h2>
    <p class="group-sub">The system is the app and hub that runs everything. It decides which protocols you can use, so pick it before you buy switches and sensors. Names link to each system's site; prices are from Amazon on {esc(data['data_captured'])}.</p>
    <p class="swipe-hint">Swipe the table sideways to see every column.</p>
    <div class="tablewrap"><table class="sys-table">
      <thead><tr><th>System</th><th>Pros</th><th>Cons</th><th>Setup</th><th>Where to buy</th></tr></thead>
      <tbody>{rows}</tbody>
    </table></div>
  </section>"""


def render_quicknav(protocols, compact=False, current=None, families=None):
    """Protocol dropdown -> review dropdown -> Go. Planned pages show as disabled options.
    compact: slim toolbar for category pages (no heading, adds a Home button).
    current: (protocol_slug, page_slug) to preselect on a category page."""
    data = {p["slug"]: [{"slug": x["slug"], "title": x["title"], "ready": bool(x.get("ready"))} for x in p["subs"]]
            for p in protocols}
    opts = "".join(f'<option value="{esc(p["slug"])}">{esc(p["name"])}</option>' for p in protocols)
    js = """(function(){
  var subs = __DATA__;
  var proto = document.getElementById('qn-protocol'), sub = document.getElementById('qn-review'), go = document.getElementById('qn-go');
  function fill(){
    var list = subs[proto.value] || [];
    sub.innerHTML = '<option value="">Choose a review\u2026</option>';
    list.forEach(function(x){
      var o = document.createElement('option');
      o.value = x.ready ? x.slug : '';
      o.textContent = x.ready ? x.title : x.title + ' (coming soon)';
      o.disabled = !x.ready;
      sub.appendChild(o);
    });
    sub.disabled = !list.length; go.disabled = true;
  }
  function open(){ if(sub.value){ window.location.href = sub.value + '.html'; } }
  proto.addEventListener('change', fill);
  sub.addEventListener('change', function(){ go.disabled = !sub.value; });
  var cur = __CURRENT__;
  if(cur){ proto.value = cur[0]; fill(); sub.value = cur[1]; go.disabled = true; }
  sub.addEventListener('keydown', function(e){ if(e.key === 'Enter'){ open(); } });
  go.addEventListener('click', open);
})();""".replace("__DATA__", json.dumps(data)).replace("__CURRENT__", json.dumps(list(current) if current else None))
    if compact:
        return f"""
  <nav class="quicknav quicknav-bar" aria-label="Jump straight to reviews">
    <div class="quicknav-controls">
      <a class="back-home" href="./">&larr; Home</a>
      <select id="qn-protocol" aria-label="Protocol">
        <option value="">Choose a protocol&hellip;</option>
        {opts}
      </select>
      <select id="qn-review" aria-label="Review" disabled>
        <option value="">Choose a review&hellip;</option>
      </select>
      <button type="button" id="qn-go" class="btn" disabled>Go</button>
    </div>
    <script>{js}</script>
  </nav>"""
    type_opts = "".join(f'<option value="{esc(slug)}">{esc(title)}</option>' for _f, title, slug, _m in (families or []))
    type_js = """(function(){
  var t=document.getElementById('qn-type'), g=document.getElementById('qn-type-go');
  var modes=document.querySelectorAll('input[name=qn-mode]');
  function setMode(){
    var m=document.querySelector('input[name=qn-mode]:checked').value;
    document.getElementById('qn-by-protocol').hidden = m!=='protocol';
    document.getElementById('qn-by-type').hidden = m!=='type';
  }
  modes.forEach(function(r){ r.addEventListener('change', setMode); });
  t.addEventListener('change', function(){ g.disabled=!t.value; });
  function open(){ if(t.value){ window.location.href=t.value+'.html'; } }
  g.addEventListener('click', open);
  t.addEventListener('keydown', function(e){ if(e.key==='Enter'){ open(); } });
  setMode();
})();"""
    type_ui = f"""
    <div class="qn-modes" role="radiogroup" aria-label="Search by">
      <span class="qn-modes-label">Search by</span>
      <label><input type="radio" name="qn-mode" value="protocol" checked> Protocol</label>
      <label><input type="radio" name="qn-mode" value="type"> Product type</label>
    </div>""" if families else ""
    type_controls = f"""
    <div class="quicknav-controls" id="qn-by-type" hidden>
      <select id="qn-type" aria-label="Product type">
        <option value="">Choose a product type&hellip;</option>
        {type_opts}
      </select>
      <button type="button" id="qn-type-go" class="btn" disabled>Go</button>
    </div>
    <script>{type_js}</script>""" if families else ""
    return f"""
  <section class="quicknav" aria-labelledby="qn-h">
    <h2 id="qn-h">Jump straight to reviews</h2>{type_ui}
    <div class="quicknav-controls" id="qn-by-protocol">
      <select id="qn-protocol" aria-label="Protocol">
        <option value="">Choose a protocol&hellip;</option>
        {opts}
      </select>
      <select id="qn-review" aria-label="Review" disabled>
        <option value="">Choose a review&hellip;</option>
      </select>
      <button type="button" id="qn-go" class="btn" disabled>Go</button>
    </div>
    <script>{js}</script>{type_controls}
  </section>"""


def render_compare(protocols):
    head = "".join(f"<th>{esc(label)}</th>" for _, label in FACT_COLUMNS)
    rows = "".join(
        f'<tr><td><a href="#{esc(p["slug"])}">{esc(p["name"])}</a></td>'
        + "".join(f"<td>{esc(p['facts'].get(key, ''))}</td>" for key, _ in FACT_COLUMNS)
        + "</tr>"
        for p in protocols)
    return f"""
  <section id="compare">
    <h2>At a glance</h2>
    <p class="swipe-hint">Swipe the table sideways to see every column.</p>
    <div class="tablewrap"><table>
      <thead><tr><th>Protocol</th>{head}</tr></thead>
      <tbody>{rows}</tbody>
    </table></div>
  </section>"""


def render_subs(p):
    items = []
    for s in p["subs"]:
        if s.get("ready"):
            items.append(f'<li><a class="sub-link" href="{esc(s["slug"])}.html">'
                         f'{esc(s["title"])} <span class="arrow">&rarr;</span></a></li>')
        else:
            items.append(f'<li><span class="sub-link soon">{esc(s["title"])}'
                         f'<span class="soon-tag">Coming soon</span></span></li>')
    return f"""
    <details class="subs">
      <summary>{esc(p['name'])} product reviews <span class="count">{len(p['subs'])}</span></summary>
      <ul class="sub-grid">{''.join(items)}</ul>
    </details>"""


def render_protocol(p):
    pros = "".join(f"<li>{esc(x)}</li>" for x in p["pros"])
    cons = "".join(f"<li>{esc(x)}</li>" for x in p["cons"])
    return f"""
  <section class="proto" id="{esc(p['slug'])}">
    <div class="proto-head">
      <h2>{esc(p['name'])}</h2>
      <span class="proto-band">{esc(p['facts']['band'])}</span>
    </div>
    <p class="proto-sum">{esc(p['summary'])}</p>
    <p class="verdict"><b>Our take:</b> {esc(p['verdict'])}</p>
    <div class="pc">
      <div class="pros"><h3>Pros</h3><ul>{pros}</ul></div>
      <div class="cons"><h3>Cons</h3><ul>{cons}</ul></div>
    </div>{render_subs(p)}
  </section>"""


def render_picker(site):
    fams = family_index(site)
    fam_opts = "".join(f'<option value="{esc(slug)}" data-wired="{1 if fam in WIRED_FAMILIES else 0}">{esc(title)}</option>'
                       for fam, title, slug, _m in sorted(fams, key=lambda f: f[1]))
    sys_opts = "".join(f'<option value="{esc(s)}">{esc(n)}</option>' for s, n in SYSTEM_NAMES.items())
    wo = "".join(f'<label class="wo-opt" title="{esc(tip)}"><input type="checkbox" name="pk-wo" value="{k}"> {esc(lbl)}</label>'
                 for k, lbl, tip in WITHOUT)
    return f"""
  <section class="quicknav picker" id="picker" aria-labelledby="pk-h">
    <h2 id="pk-h">Not sure what to buy? Answer three questions</h2>
    <div class="pk-q"><label for="pk-sys"><span class="pk-n">1</span> What runs your smart home?</label>
      <select id="pk-sys"><option value="">Nothing yet, or not sure</option>{sys_opts}</select></div>
    <div class="pk-q"><label for="pk-fam"><span class="pk-n">2</span> What do you want to add?</label>
      <select id="pk-fam"><option value="">Choose a device type...</option>{fam_opts}</select></div>
    <div class="pk-q"><span class="pk-lbl"><span class="pk-n">3</span> Anything it has to work without?</span>
      <div class="wo-row">{wo}</div></div>
    <button type="button" class="btn" id="pk-go" disabled>Show my picks</button>
    <div id="pk-out" class="pk-out" aria-live="polite"></div>
  </section>
  <script src="assets/picker.js?v={PICKER_VERSION}" defer></script>"""


WIRED_FAMILIES = {"light-switches", "dimmers", "fan-controls", "outlets", "relays", "240v-relays"}


def render_request_form(site):
    return request_form.render(
        site.get("request_endpoint", ""),
        "Missing a protocol, device type or feature?",
        "Tell us what you'd like reviewed or added, and we'll email you when it's live.",
        "A device type, protocol or feature you couldn't find here")


def build_home(site):
    protos = site["protocols"]
    body = f"""
  {render_seasonal_strip()}
  {render_best_of_link()}
  {render_quicknav(protos, families=family_index(site))}
  {render_picker(site)}
  <div class="or-divider" role="separator">- OR -</div>
  <p class="or-note">Not sure where to start? Explore the pros and cons of each smart home system and protocol below, then dive into the reviews that fit your setup.</p>
  <section class="lead home">
    <h1>Pick your system, then your protocol</h1>
    <p class="sub">{esc(site['description'])}</p>
  </section>
  {render_jump(protos)}
  {render_systems(site, load("systems.json"))}
  {render_compare(protos)}
  <h2 class="section-head">Pros and cons by protocol</h2>
  <p class="group-sub">Open the reviews list under any protocol to see the device types we cover on it.</p>
  {''.join(render_protocol(p) for p in protos)}
  {render_request_form(site)}"""
    base = base_url(site)
    org = {"@context": "https://schema.org", "@type": "Organization", "name": site["brand"],
           "url": f"{base}/" if base else "", "logo": f"{base}/assets/logo.jpg" if base else ""}
    if site.get("same_as"):
        org["sameAs"] = site["same_as"]
    # No SearchAction here: Google crawled its URL template (search.html?q={search_term_string})
    # literally and reported it as "Excluded by 'noindex' tag" (2026-11-09). search.html stays
    # noindex on purpose, and Google no longer shows a sitelinks search box, so the markup did nothing.
    website = {"@context": "https://schema.org", "@type": "WebSite", "name": site["brand"],
               "url": f"{base}/" if base else "", "description": site["description"]}
    # The public home (docs/index.html) is the React page react_home.py builds at the end of main().
    # This classic page stays as docs/index-classic.html (noindex, canonical to the home): the
    # React page reads its text sections from it, and it is the fallback if the React build fails.
    args = dict(canonical=f"{base}/" if base else "", structured_data=jsonld(org, website),
                download=ALL_CSV if base else None)
    title = f"{site['brand']}: smart home protocols compared"
    (OUT / "index-classic.html").write_text(page(site, title, body, is_home=True, noindex=True, **args), encoding="utf-8")
    return page(site, title, body, is_home=True, **args)


# --------------------------------------------------------------------------- category pages
# Each ready sub-page has data/pages/<slug>.json: products (up to 10), one avoid pick,
# award rules, scoring weights, spec/table columns, and a buyer's guide.

def amazon_url(site, asin):
    base = f"https://{site['amazon_domain']}/dp/{asin}"
    return f"{base}?tag={site['affiliate_tag']}&linkCode=ll1" if site["affiliate_tag"] else base



AMZ_SIZE_RE = re.compile(r"(\._[^/]*_)?\.(jpg|jpeg|png)$", re.I)


def thumb(url, size=320):
    """On-page product image at `size` px on the long side. Cards show images at 96 to 150 CSS px,
    so Amazon's 1000 to 1500 px originals cost 5 to 8 times the bytes for no visible gain. JSON-LD,
    share images and the agent JSON keep the full-size URL."""
    if not url or "m.media-amazon.com/images/I/" not in url:
        return url
    return AMZ_SIZE_RE.sub(lambda m: f"._AC_US{size}_.{m.group(2)}", url)


def money(v):
    return f"${v:,.2f}"


def unit_note(p, cls="unit"):
    n = pack_size(p)
    return f'<div class="{cls}">{money(p["price"] / n)} each &middot; {n}-pack</div>' if n > 1 else ""


def stars(rating):
    pct = round(rating / 5 * 100)
    return f'<span class="stars" role="img" style="--pct:{pct}%" aria-label="{rating} out of 5 stars"></span>'


def score_product(p, cat):
    """See awards.score_product (shared with merge.py)."""
    return awards.score_product(p, cat)


def rank_products(cat):
    awards.resolve(cat)  # scores every product and picks each award from the data
    for p in cat["products"]:
        p["awards"] = []
    ranked = sorted(cat["products"], key=lambda p: (-p["score"], -p["reviews_count"]))
    for i, p in enumerate(ranked, 1):
        p["rank"] = i
    by_asin = {p["asin"]: p for p in ranked}
    for a in cat.get("awards", []):
        by_asin[a["asin"]]["awards"].append(a)
    return ranked


def spec_value(p, field):
    if field.get("type") == "bool":
        return "Yes" if p["features"].get(field["key"]) else "No"
    v = p["specs"].get(field["key"])
    return "&mdash;" if v in (None, "") else esc(v)


def render_award(a, p, site):
    return f"""
    <a class="hero-card {esc(a['kind'])}" {data_attrs(p, award=a['label'], systems=" ".join(p.get('systems', [])), ok=p.get('_ok'))} href="{amazon_url(site, p['asin'])}" target="_blank" rel="sponsored nofollow noopener">
      <span class="hero-tag">{esc(a['label'])}</span>
      <img src="{esc(thumb(p['image']))}" alt="{esc(p['name'])}" loading="lazy">
      <div class="hero-body">
        {best_of.ribbons(p['asin'], link=False)}
        <div class="hero-brand">{esc(p['brand'])}</div>
        <div class="hero-name">{esc(p['brand'])} {esc(p['model'])}</div>
        <div class="hero-meta">{stars(p['rating'])} <b>{p['rating']}</b> <span class="muted">({p['reviews_count']:,})</span></div>
        <p class="hero-why">{esc(a['why'])}</p>
        <div class="hero-price">{money(p['price'])}</div>{unit_note(p)}
        <span class="btn">View on Amazon &rarr;</span>
      </div>
    </a>"""


def render_table(ranked, avoid, columns, noun="product"):
    heads = "".join(f"<th>{esc(c['label'])}</th>" for c in columns)
    rows = []
    for p in ranked:
        cells = "".join(f"<td>{spec_value(p, c)}</td>" for c in columns)
        rows.append(f'<tr data-systems="{esc(" ".join(p["systems"]))}" data-ok="{esc(p.get("_ok", ""))}"><td class="c">{p["rank"]}</td>'
                    f'<td><a href="#{esc(p["asin"])}">{esc(p["brand"])} {esc(p["model"])}</a></td>'
                    f'<td>{money(p["price"])}{unit_note(p)}</td><td class="c">{p["rating"]}</td>'
                    f'<td class="c">{p["reviews_count"]:,}</td><td>{sys_icons(p["systems"], p.get("systems_label", "Standalone"))}</td>{cells}<td class="c"><b>{p["score"]}</b></td></tr>')
    for a in avoid:
        rows.append(f'<tr class="avoid-row" data-systems="{esc(" ".join(a["systems"]))}" data-ok="{esc(a.get("_ok", ""))}"><td class="c">&#10005;</td>'
                    f'<td><a href="#avoid-{esc(a["asin"])}">{esc(a["brand"])} {esc(a["model"])}</a></td>'
                    f'<td>{money(a["price"])}</td><td class="c">{a["rating"]}</td>'
                    f'<td class="c">{a["reviews_count"]:,}</td><td>{sys_icons(a["systems"], a.get("systems_label", "Standalone"))}</td>'
                    f'<td colspan="{len(columns)}">{esc(a["flag"])}</td><td class="c"><b>AVOID</b></td></tr>')
    return (f'<div class="tablewrap"><table class="ptable"><thead><tr><th>#</th><th>{esc(noun.capitalize())}</th><th>Price</th>'
            f'<th>Rating</th><th>Reviews</th><th>Works with</th>{heads}<th>Score</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def render_card(p, site, spec_fields):
    url = amazon_url(site, p["asin"])
    badges = "".join(f'<span class="badge {esc(a["kind"])}">{esc(a["label"])}</span>' for a in p["awards"])
    specs = "".join(f'<div class="spec"><dt>{esc(f["label"])}</dt><dd>{spec_value(p, f)}</dd></div>'
                    for f in spec_fields)
    pros = "".join(f"<li>{esc(x)}</li>" for x in p["pros"])
    cons = "".join(f"<li>{esc(x)}</li>" for x in p["cons"])
    bought = f'<div class="tiny muted">{esc(p["bought"])}</div>' if p.get("bought") else ""
    return f"""
    <article class="card{' awarded' if p['awards'] else ''}" id="{esc(p['asin'])}" {data_attrs(p, award=(p['awards'][0]['label'] if p['awards'] else None), systems=" ".join(p.get('systems', [])), ok=p.get('_ok'))}>
      <div class="rank">#{p['rank']}</div>
      <div class="card-head">
        <div class="card-img"><img src="{esc(thumb(p['image']))}" alt="{esc(p['name'])}" loading="lazy"></div>
        <div class="card-title">
          {best_of.ribbons(p['asin'])}
          <div class="badges">{badges}</div>
          <div class="brand">{esc(p['brand'])}</div>
          <h3>{esc(p['name'])}</h3>
          <div class="rate">{stars(p['rating'])} <b>{p['rating']}</b> <span class="muted">{p['reviews_count']:,} reviews</span></div>
          <div class="scorebar"><span style="width:{p['score']}%"></span><em>Score {p['score']}/100</em></div>
        </div>
        <div class="card-buy">
          <div class="price">{money(p['price'])}</div>{unit_note(p)}
          <a class="btn" href="{url}" target="_blank" rel="sponsored nofollow noopener">Check price on Amazon</a>
          {bought}
        </div>
      </div>
      <p class="verdict">{esc(p['verdict'])}</p>
      <dl class="specs">{specs}</dl>
      <div class="pc">
        <div class="pros"><h4>Pros</h4><ul>{pros}</ul></div>
        <div class="cons"><h4>Cons</h4><ul>{cons}</ul></div>
      </div>
    </article>"""


def render_avoid(avoid, site, noun):
    cards = []
    for a in avoid:
        reasons = "".join(f"<li>{esc(r)}</li>" for r in a["reasons"])
        cards.append(f"""
      <article class="avoid-card" id="avoid-{esc(a['asin'])}" {data_attrs(a, avoid="true", systems=" ".join(a.get('systems', [])))}>
        <span class="avoid-flag">&#10005; Avoid</span>
        <div class="avoid-head">
          <div class="card-img"><img src="{esc(thumb(a['image']))}" alt="{esc(a['name'])}" loading="lazy"></div>
          <div class="card-title">
            <div class="brand">{esc(a['brand'])}</div>
            <h3>{esc(a['name'])}</h3>
            <div class="rate">{stars(a['rating'])} <b>{a['rating']}</b> <span class="muted">{a['reviews_count']:,} reviews &middot; {money(a['price'])}</span></div>
          </div>
        </div>
        <p class="verdict"><b>{esc(a['verdict'])}</b></p>
        <div class="reasons"><h4>Why we'd skip it</h4><ul>{reasons}</ul></div>
        <a class="btn ghost" href="{amazon_url(site, a['asin'])}" target="_blank" rel="sponsored nofollow noopener">See the listing on Amazon (so you recognize it)</a>
      </article>""")
    return f"""
  <section class="avoid" id="avoid">
    <h2>The one to avoid</h2>
    <p class="avoid-lead">This {esc(noun)} turns up in the search results but has problems serious enough that we'd keep looking.</p>
    {''.join(cards)}
  </section>"""


def quick_answer(site, cat, ranked):
    """The page's answer in a few dated lines: each award winner with price, rating and a one-line
    reason, plus the listing to avoid. Shown at the top of the page and copied into the JSON and
    markdown twins, so a person or an agent gets the answer without reading the whole page."""
    by_asin = {p["asin"]: p for p in ranked}
    picks = []
    for a in cat.get("awards", []):
        p = by_asin.get(a["asin"])
        if not p:
            continue
        picks.append({"label": a["label"], "asin": p["asin"], "name": f"{p['brand']} {p['model']}",
                      "price": p.get("price"), "rating": p.get("rating"), "reviews_count": p.get("reviews_count"),
                      "reason": p.get("verdict") or a.get("why"), "amazon_url": amazon_url(site, p["asin"])})
    avoid = [{"asin": a["asin"], "name": f"{a['brand']} {a['model']}", "reason": a.get("verdict"),
              "amazon_url": amazon_url(site, a["asin"])} for a in cat.get("avoid", [])]
    lead = ""
    if picks:
        top = picks[0]
        lead = (f"Our top pick is the {top['name']} at {money(top['price'])}, rated {top['rating']} stars "
                f"from {top['reviews_count']:,} Amazon reviews (prices checked {nice_date(cat['data_captured'])}).")
    return {"as_of": cat["data_captured"], "lead": lead, "picks": picks, "avoid": avoid}


def render_quick_answer(qa):
    if not qa["picks"]:
        return ""
    rows = "".join(
        f'<li><b>{esc(p["label"])}:</b> <a href="{p["amazon_url"]}" target="_blank" rel="sponsored nofollow noopener">'
        f'{esc(p["name"])}</a>, {money(p["price"])}, {p["rating"]} stars ({p["reviews_count"]:,} reviews). '
        f'{esc(p["reason"] or "")}</li>' for p in qa["picks"])
    rows += "".join(f'<li><b>Skip:</b> <a href="#avoid-{esc(a["asin"])}">{esc(a["name"])}</a>. {esc(a["reason"] or "")}</li>'
                    for a in qa["avoid"])
    return f"""
  <section class="quick-answer" id="quick-answer" aria-label="Quick answer">
    <h2>Quick answer</h2>
    <p>{esc(qa['lead'])}</p>
    <ul>{rows}</ul>
  </section>"""


def render_sibling_links(proto, cat):
    """Links to the other finished review pages for the same protocol (e.g. Z-Wave switches <-> dimmers)."""
    links = [f'<a class="sub-link" href="{esc(s["slug"])}.html">{esc(s["title"])} <span class="arrow">&rarr;</span></a>'
             for s in proto["subs"] if s.get("ready") and s["slug"] != cat["slug"]]
    if not links:
        return ""
    return f"""
  <section id="more">
    <h2>More {esc(proto['name'])} reviews</h2>
    <div class="sub-grid flat">{''.join(links)}</div>
  </section>"""


# Families that link to each other's all-protocols page from their review pages (relays <-> 240 V relays).
RELATED_FAMILIES = {"relays": ("240v-relays",), "240v-relays": ("relays",)}


def render_family_links(site, cat):
    """Links to the same product type on the other protocols (e.g. every light-switch page),
    plus the all-protocols product-type page."""
    links = []
    if cat.get("family_title"):
        links.append(f'<a class="sub-link fam-all" href="{esc(family_slug(cat["family_title"]))}.html">Compare all '
                     f'{esc(family_display(cat["family_title"]).lower())} on one page <span class="arrow">&rarr;</span></a>')
    for fam, title, slug, _m in family_index(site):
        if fam in RELATED_FAMILIES.get(cat.get("family"), ()):
            links.append(f'<a class="sub-link fam-all" href="{esc(slug)}.html">Compare all '
                         f'{esc(title.lower())} on one page <span class="arrow">&rarr;</span></a>')
    for proto in site["protocols"]:
        for s in proto["subs"]:
            if s.get("ready") and s.get("family") == cat.get("family") and s["slug"] != cat["slug"]:
                links.append(f'<a class="sub-link" href="{esc(s["slug"])}.html">{esc(s["title"])} <span class="arrow">&rarr;</span></a>')
    if not links:
        return ""
    return f"""
  <section id="other">
    <h2>{esc(cat['family_title'])} on other protocols</h2>
    <div class="sub-grid flat">{''.join(links)}</div>
  </section>"""


TABLE_FILTER_JS = """document.addEventListener('DOMContentLoaded',function(){
  var sel=document.getElementById('t-sys'), count=document.getElementById('t-count');
  var boxes=[].slice.call(document.querySelectorAll('input[name=t-wo]'));
  var rows=[].slice.call(document.querySelectorAll('#compare .ptable tbody tr'));
  var total=rows.filter(function(r){return !r.classList.contains('avoid-row');}).length, noun=count.dataset.noun;
  function apply(){
    var s=sel?sel.value:'', shown=0, wo=boxes.filter(function(b){return b.checked;});
    rows.forEach(function(r){
      var ok=(!s||(' '+r.dataset.systems+' ').indexOf(' '+s+' ')>=0)&&woOK(r,boxes);
      r.hidden=!ok; if(ok&&!r.classList.contains('avoid-row')) shown++;
    });
    var parts=[]; if(s) parts.push('work with '+sel.options[sel.selectedIndex].text);
    if(wo.length) parts.push('work without '+wo.map(function(b){return 'a '+b.parentNode.textContent.trim().toLowerCase();}).join(' or '));
    count.textContent = parts.length ? shown+' of '+total+' '+noun+' '+parts.join(' and ') : '';
    fitMark(s, s ? sel.options[sel.selectedIndex].text : '', wo, parts, noun);
    var u=new URL(location.href); if(s) u.searchParams.set('system',s); else u.searchParams.delete('system');
    if(wo.length) u.searchParams.set('without',wo.map(function(b){return b.value;}).join(',')); else u.searchParams.delete('without');
    if(u.href!==location.href) history.replaceState(null,'',u.href);
  }
  // The picks and the full ranking follow the same filter as the table: cards that don't fit are dimmed
  // (never hidden, so the ranking stays whole) and a bar at the top says what is applied.
  function fitMark(s, sname, wo, parts, noun){
    var bar=document.getElementById('fit-bar'); if(!bar) return;
    var on=!!s||wo.length>0, fit=0, n=0;
    [].slice.call(document.querySelectorAll('#picks .hero-card, #ranked .card')).forEach(function(c){
      var ok=(!s||(' '+(c.dataset.systems||'')+' ').indexOf(' '+s+' ')>=0)&&woOK(c,wo);
      c.classList.toggle('nofit',on&&!ok);
      if(c.classList.contains('card')){n++; if(ok) fit++;}
    });
    bar.textContent=''; bar.hidden=!on&&!missing&&!fixedNote; if(bar.hidden) return;
    if(fixedNote){ var fx=document.createElement('span'); fx.className='fit-fixed'; fx.textContent=fixedNote+' '; bar.appendChild(fx); }
    if(!on&&!missing) return;
    if(!on){ var names=JSON.parse(bar.dataset.names||'{}'), m=document.createElement('span');
      m.textContent='None of these '+noun+' list '+(names[missing]||missing)+' support, so all of them are shown.'; bar.appendChild(m); missing=''; return; }
    var t=document.createElement('span');
    t.textContent='Showing '+noun+' that '+parts.join(' and ')+': '+(fit===n?'all '+n+' fit. ':fit===0?'none of the '+n+' fit, so all are dimmed. ':fit+' of '+n+' fit; the rest are dimmed. ');
    var b=document.createElement('button'); b.type='button'; b.className='fit-clear'; b.textContent='Show all';
    b.addEventListener('click',function(){ if(sel) sel.value=''; boxes.forEach(function(x){x.checked=false;}); fixedNote=''; apply(); });
    bar.appendChild(t); bar.appendChild(b);
  }
  if(sel) sel.addEventListener('change',apply);
  boxes.forEach(function(b){b.addEventListener('change',apply);});
  var q=new URLSearchParams(location.search), missing='', fixedNote='';
  // A "without" filter asked for in the link that this page has no box for: every product here passes it,
  // or none does. Say which instead of dropping it silently.
  (function(){ var bar=document.getElementById('fit-bar'), fixed=JSON.parse((bar&&bar.dataset.woFixed)||'{}'), w=(q.get('without')||'').split(',');
    var what={neutral:'a neutral wire',hub:'a hub',sub:'a subscription'}, all=[], none=[];
    w.forEach(function(k){ if(!what[k]||boxes.some(function(b){return b.value===k;})) return; if(fixed[k]==='all') all.push(what[k]); if(fixed[k]==='none') none.push(what[k]); });
    var n=count.dataset.noun, t=[];
    if(all.length) t.push('All of these '+n+' work without '+all.join(' or ')+'.');
    if(none.length) t.push('Every one of these '+n+' needs '+none.join(' and ')+", so that filter can't narrow this list.");
    fixedNote=t.join(' '); })();
  if(sel&&q.get('system')){ sel.value=q.get('system'); if(sel.value!==q.get('system')){ sel.value=''; missing=q.get('system'); } }
  woInit(boxes);
  apply();
});"""


# Built by research/requirements.py: what each product needs (neutral wire, hub, subscription).
REQ = json.loads((DATA / "requirements.json").read_text(encoding="utf-8")) if (DATA / "requirements.json").exists() else {}
WITHOUT = [("neutral", "Neutral wire", "Only products whose listing says no neutral wire is needed."),
           ("hub", "Hub", "Hides products that need a separate hub, bridge, gateway, or Thread border router."),
           ("sub", "Subscription", "Hides products whose main job (recording, for cameras and doorbells) needs a paid plan.")]


def req_ok(slug, asin):
    """Space-separated list of the things this product works WITHOUT, for the data-ok attribute."""
    r = REQ.get(slug, {}).get(asin)
    if not r:
        return ""
    ok = []
    if r.get("neutral") == "no":
        ok.append("neutral")
    if r.get("hub") is False:
        ok.append("hub")
    if not r.get("sub"):
        ok.append("sub")
    return " ".join(ok)


def render_without(prefix, oks):
    """Checkboxes for the requirements that actually split this set of products."""
    n = len(oks)
    opts = []
    for key, label, tip in WITHOUT:
        have = sum(1 for o in oks if key in o.split())
        if 0 < have < n:
            opts.append(f'<label class="wo-opt" title="{esc(tip)}"><input type="checkbox" name="{prefix}-wo" value="{key}"> {esc(label)}</label>')
    if not opts:
        return ""
    return f'<div class="wo-row"><span class="wo-label">Must work without:</span>{"".join(opts)}</div>'


WO_JS = """function woOK(r,boxes){var ok=' '+(r.dataset.ok||'')+' ';return boxes.every(function(b){return !b.checked||ok.indexOf(' '+b.value+' ')>=0;});}
function woInit(boxes){var w=new URLSearchParams(location.search).get('without');if(w){w=w.split(',');boxes.forEach(function(b){b.checked=w.indexOf(b.value)>=0;});}}"""


def wo_fixed(ranked):
    """Requirements that don't split this page: "all" when every pick works without it, "none" when none does.
    The page has no checkbox for these; the fit bar explains them when a link asks for one."""
    oks = [set((p.get("_ok") or "").split()) for p in ranked]
    out = {}
    for key, _, _ in WITHOUT:
        have = sum(1 for o in oks if key in o)
        if oks and have == len(oks):
            out[key] = "all"
        elif oks and have == 0:
            out[key] = "none"
    return out


def render_system_filter(ranked, avoid, noun):
    """'Works with' dropdown for the side-by-side table; lists only systems this page's products support."""
    present = {s for p in list(ranked) + list(avoid) for s in p.get("systems", [])}
    systems = [s for s in SYSTEM_NAMES if s in present]
    without = render_without("t", [p.get("_ok", "") for p in ranked])
    if not systems and not without:
        return ""
    opts = "".join(f'<option value="{esc(s)}">{esc(SYSTEM_NAMES[s])}</option>' for s in systems)
    plural = noun if noun.endswith("s") else noun + ("es" if noun.endswith(("ch", "sh", "x", "z")) else "s")
    sys_sel = f'<label>Works with <select id="t-sys"><option value="">Any system</option>{opts}</select></label>' if systems else ""
    return f"""<div class="fam-filters table-filter">
      {sys_sel}
      <span class="muted tiny" id="t-count" data-noun="{esc(plural)}"></span>
    </div>
    {without}
    <script>{WO_JS}{TABLE_FILTER_JS}</script>"""


def build_category(site, proto, sub):
    cat = load(f"pages/{sub['slug']}.json")
    ranked = rank_products(cat)
    # Titles are written as "The 10 Best ..."; keep the number honest on shorter lists.
    cat["title"] = re.sub(r"\b\d+ Best\b", f"{len(ranked)} Best", cat["title"])
    for p in list(ranked) + cat["avoid"]:
        p["_ok"] = req_ok(sub["slug"], p["asin"])
    by_asin = {p["asin"]: p for p in ranked}
    awards = "".join(render_award(a, by_asin[a["asin"]], site) for a in cat["awards"])
    cards = "".join(render_card(p, site, cat["spec_fields"]) for p in ranked)
    guide = "".join(f"<details><summary>{esc(g['q'])}</summary><p>{esc(g['a'])}</p></details>"
                    for g in cat["buyers_guide"])
    n = len(ranked)
    system_link = system_pages.collect(sys.modules[__name__], site, proto, sub, cat, ranked)
    jump = ('<nav class="jump" aria-label="On this page"><a href="#picks" class="jump-all">Top picks</a>'
            '<a href="#compare">Compare</a><a href="#ranked">Full list</a>'
            + ('<a href="#avoid" class="avoid-link">Avoid</a>' if cat["avoid"] else "")
            + '<a href="#guide">Buyer\'s guide</a></nav>')
    body = f"""
  {render_quicknav(site["protocols"], compact=True, current=(proto["slug"], sub["slug"]))}
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; <a href="./#{esc(proto['slug'])}">{esc(proto['name'])}</a> &rsaquo; {esc(sub['title'])}</nav>
  <div class="fit-bar" id="fit-bar" role="status" data-names="{esc(json.dumps(SYSTEM_NAMES))}" data-wo-fixed="{esc(json.dumps(wo_fixed(ranked)))}" hidden></div>
  <section class="lead">
    <h1>{esc(cat['title'])}</h1>
    <p class="sub">{esc(cat['subtitle'])}</p>
    <p class="intro">{esc(cat['intro'])}</p>
    {render_updated(cat.get('updated', cat['data_captured']), cat['data_captured'], cat.get('changes'))}
  </section>
  {render_quick_answer(quick_answer(site, cat, ranked))}{system_link}
  {jump}
  <section id="picks">
    <h2>Our picks</h2>
    <div class="heroes">{awards}</div>
  </section>
  <section id="compare">
    <h2>Side-by-side</h2>
    {render_system_filter(ranked, cat['avoid'], cat.get('noun', 'product'))}
    <p class="swipe-hint">Swipe the table sideways to see every column.</p>
    {render_table(ranked, cat['avoid'], cat['table_columns'], cat.get('noun', 'product'))}
    <p class="tiny muted legend">Works with: hover or tap an icon for the system name. A system is shown when it supports the product directly or through the hub the listing requires.{(' ' + esc(cat['systems_note'])) if cat.get('systems_note') else ''}</p>
  </section>
  <section id="ranked">
    <h2>The full ranking</h2>
    <p class="group-sub">Scored out of 100: {round(cat['weights']['rating']*100)}% customer rating, {round(cat['weights']['reviews']*100)}% review volume, {round(cat['weights']['features']*100)}% features. <a href="how-we-rank.html">How we rank</a></p>
    {cards}
  </section>
  {render_avoid(cat['avoid'], site, cat.get('noun', 'product')) if cat['avoid'] else ''}
  <section id="guide" class="guide">
    <h2>Buyer's guide</h2>
    {guide}
  </section>
  {render_sibling_links(proto, cat)}
  {render_family_links(site, cat)}"""
    base = base_url(site)
    url = f"{base}/{sub['slug']}.html" if base else ""
    items = {"@context": "https://schema.org", "@type": "ItemList", "@id": f"{url}#ranking", "name": cat["title"],
             "numberOfItems": len(ranked),
             "itemListElement": [{"@type": "ListItem", "position": p["rank"], "name": p["name"],
                                  "url": amazon_url(site, p["asin"]), "item": product_ld(p, site)} for p in ranked]}
    title = f"{cat['title']} ({cat['data_captured'][:4]}) | {site['brand']}"
    webpage = webpage_ld(site, url, title, cat, items["@id"]) if url else None
    faq = {"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": g["q"],
                           "acceptedAnswer": {"@type": "Answer", "text": g["a"]}} for g in cat["buyers_guide"]]}
    share_img = next((by_asin[a["asin"]]["image"] for a in cat["awards"]
                      if a.get("kind") == "overall" and a["asin"] in by_asin),
                     ranked[0]["image"] if ranked else None)
    (OUT / f"{sub['slug']}.html").write_text(
        page(site, title, body,
             description=cat["intro"], canonical=url, structured_data=jsonld(items, webpage, faq),
             updated=nice_date(cat.get("updated", cat["data_captured"])),
             alternate=f"{sub['slug']}.json" if url else None, image=share_img,
             download=f"{sub['slug']}.csv" if url else None),
        encoding="utf-8")
    if url:
        write_page_json(site, proto, sub, cat, ranked, url)
        write_page_csv(site, proto, sub, cat, ranked, url)
    picks = ", ".join(f"{a['label']} = {by_asin[a['asin']]['brand']} {by_asin[a['asin']]['model']}" for a in cat["awards"])
    print(f"  {sub['slug']}: {n} products + {len(cat['avoid'])} avoid; {picks}")
    return url, cat["data_captured"]


# --------------------------------------------------------------------------- seasonal pages
# Gift guides and the Black Friday price-to-beat page, generated from the ranked category
# pages so every pick stays in step with its page. Copy lives in data/seasonal.json.
SEASONAL = json.loads((DATA / "seasonal.json").read_text(encoding="utf-8")) if (DATA / "seasonal.json").exists() else {}

# A holiday "phase" (seasonal.json: "phase": {"from": "YYYY-MM-DDTHH:MM", theme, label, title,
# subtitle, intro, logo_note, deal_name, faq_heading}) swaps a holiday page's look and wording at
# that minute, e.g. Black Friday -> Cyber Monday. A build after "from" renders the phase plainly;
# pages built before it carry data-phase-* attributes and PHASE_JS flips them in the browser.
PHASE_JS = ("document.querySelectorAll('[data-phase-from]').forEach(function(e){"
            "if(n<d(e.getAttribute('data-phase-from')))return;"
            "var c=e.getAttribute('data-phase-cls');"
            "if(c!==null)e.className=e.className.replace(/(^|\\s)hol(-\\S+)?(?=\\s|$)/g,'')+c;"
            "var t=e.getAttribute('data-phase-text');"
            "if(t!==null){var f=e.firstChild;if(f&&f.nodeType==3&&e.children.length)f.nodeValue=t+' ';else e.textContent=t;}"
            "var x=e.getAttribute('data-phase-doc');if(x)document.title=x;});")

REVEAL_JS = ("<script>(function(){function d(s){var p=s.split(/[-T:]/);return new Date(+p[0],p[1]-1,+p[2],+(p[3]||0),+(p[4]||0));}"
             "var n=new Date();"
             "document.querySelectorAll('[data-show-from]').forEach(function(e){"
             "if(n>=d(e.getAttribute('data-show-from')))e.hidden=false;});"
             "document.querySelectorAll('[data-hide-from]').forEach(function(e){"
             "if(n>=d(e.getAttribute('data-hide-from')))e.hidden=true;});"
             + PHASE_JS + "})();</script>")


def seasonal_pages():
    """[(slug, label, (link_from, link_until))] of enabled seasonal pages. On-site links show
    only from link_from up to (not including) link_until; the page stays live and indexed."""
    out = [(g["slug"], g.get("label") or g["title"], (g.get("link_from"), g.get("link_until")))
           for g in SEASONAL.get("gifts", []) if g.get("enabled")]
    out += [(h["slug"], h.get("label") or h["title"], (h.get("link_from"), h.get("link_until")))
            for h in holiday_configs()]
    return out


def holiday_configs():
    """Every enabled holiday deal page, normalized: the black_friday block (kept under its own
    key because scripts/make_pins.py reads it) plus each entry of the holidays list. Each config
    has slug, label, key_dates [{label, date}], dates_note, deal_name and faq_heading."""
    out = []
    bf = SEASONAL.get("black_friday")
    if bf and bf.get("enabled"):
        out.append({"key_dates": [{"label": "Black Friday", "date": bf["black_friday"]},
                                  {"label": "Cyber Monday", "date": bf["cyber_monday"]}],
                    "dates_note": "Early deals usually start the week before.",
                    "deal_name": "Black Friday", "faq_heading": "Black Friday smart home questions",
                    **bf})
    out += [dict(h) for h in SEASONAL.get("holidays", []) if h.get("enabled")]
    for h in out:  # a phase that has started replaces the fields it names; one still ahead waits
        ph = h.get("phase")
        h["_phase_pending"] = ph if ph and NOW < when(ph["from"]) else None
        if ph and not h["_phase_pending"]:
            h.update({k: v for k, v in ph.items() if k != "from"})
    return sorted(out, key=lambda h: h["key_dates"][0]["date"])


NOW = datetime.datetime.now()  # local time; phases switch on the minute


def when(s):
    """datetime from 'YYYY-MM-DD' (midnight) or 'YYYY-MM-DDTHH:MM'."""
    return datetime.datetime.fromisoformat(s if "T" in s else s + "T00:00")


def phase_attrs(cfg, text=None, cls=None, doc=None):
    """data-phase-* attributes for an element that changes when cfg's pending phase starts."""
    ph = cfg.get("_phase_pending")
    if not ph:
        return ""
    out = f' data-phase-from="{esc(ph["from"])}"'
    if text is not None:
        out += f' data-phase-text="{esc(text)}"'
    if cls is not None:
        out += f' data-phase-cls="{esc(cls)}"'
    if doc is not None:
        out += f' data-phase-doc="{esc(doc)}"'
    return out


def phase_value(cfg, key):
    """What cfg[key] becomes once its pending phase starts."""
    ph = cfg.get("_phase_pending") or {}
    return ph.get(key, cfg.get(key))



# Holiday buttons wear their holiday: a seasonal.json holiday entry may set "theme" explicitly;
# otherwise the slug picks one below (first keyword match wins). A holiday that matches nothing
# gets the generic "festive" look and the build prints a warning, so add a keyword (and CSS in
# HOLIDAY_THEME_CSS) or set "theme" on the entry. Gift guides are year-round and stay plain.
HOLIDAY_THEMES = [
    ("patriotic", ("veterans", "memorial", "july-4", "4th-of-july", "fourth-of-july", "independence",
                   "presidents", "labor-day", "flag-day")),
    ("christmas", ("christmas", "xmas")),
    ("new-year", ("new-year", "new-years")),
    ("black-friday", ("black-friday",)),
    ("cyber-monday", ("cyber-monday",)),
    ("prime-day", ("prime-day", "prime-big-deal")),
    ("thanksgiving", ("thanksgiving",)),
    ("halloween", ("halloween",)),
    ("valentines", ("valentine",)),
    ("st-patricks", ("st-patrick", "saint-patrick")),
    ("easter", ("easter",)),
    ("mothers-day", ("mothers-day", "mother-s-day")),
    ("fathers-day", ("fathers-day", "father-s-day")),
    ("back-to-school", ("back-to-school",)),
]
HOLIDAY_THEME_NAMES = {t for t, _ in HOLIDAY_THEMES} | {"festive"}


def holiday_theme(cfg):
    """Theme name for a holiday config: its "theme" key, else the first slug keyword match."""
    if cfg.get("theme") in HOLIDAY_THEME_NAMES:
        return cfg["theme"]
    slug = cfg.get("slug", "")
    for theme, words in HOLIDAY_THEMES:
        if any(w in slug for w in words):
            return theme
    print(f"  WARNING: holiday {slug!r} has no button theme; using 'festive'. "
          f"Set \"theme\" in seasonal.json or add it to HOLIDAY_THEMES.")
    return "festive"


def strip_phase_attrs(slug):
    """Phase attributes for a holiday page's strip button: new theme class and label."""
    for h in holiday_configs():
        if h.get("slug") == slug and h["_phase_pending"]:
            nh = {**h, **h["_phase_pending"]}
            return phase_attrs(h, text=nh.get("label") or nh["title"], cls=f" hol hol-{holiday_theme(nh)}")
    return ""


def seasonal_theme_class(slug):
    """' hol hol-<theme>' for a holiday page's strip button, '' for gift guides."""
    for h in holiday_configs():
        if h.get("slug") == slug:
            return f" hol hol-{holiday_theme(h)}"
    return ""


# Header logo wears the same holiday theme while that holiday's strip button is visible
# (link_from up to link_until; when windows overlap the later-starting holiday wins), plus an
# optional one-line "logo_note" from seasonal.json under the logo. Build time renders today's
# state; HOL_HEAD_JS re-checks the date in the browser so it flips on the right day without a build.
# Per theme: (background, border, outer ring, logo text, note text, stripe band or none).
HOLIDAY_LOGO = {
    "patriotic": ("radial-gradient(circle,rgba(255,255,255,.3) 1px,transparent 1.6px) 0 0/12px 12px,#0a3161",
                  "#fff", "#b22234", "#fff", "#fff", "repeating-linear-gradient(180deg,#b22234 0 3px,#fff 3px 6px)"),
    "christmas": ("#0b5d2a", "#c8102e", "#fff", "#fff", "#ff5a6e", "repeating-linear-gradient(135deg,#c8102e 0 6px,#fff 6px 12px)"),
    "new-year": ("radial-gradient(circle,rgba(245,215,110,.75) 1px,transparent 1.6px) 0 0/14px 14px,linear-gradient(135deg,#0b0b1e,#2a1f5c)",
                 "#d4af37", "#d4af37", "#f5d76e", "#f5d76e", "none"),
    "black-friday": ("#000", "#ffd400", "#ffd400", "#ffd400", "#ffd400", "none"),
    "cyber-monday": ("linear-gradient(135deg,#0f0c29,#302b63)", "#ff00c8", "#00e5ff", "#00e5ff", "#00e5ff", "none"),
    "prime-day": ("linear-gradient(135deg,#0b3d91,#00a8e1)", "#ffb400", "#ffb400", "#fff", "#4fc3f7", "none"),
    "thanksgiving": ("linear-gradient(135deg,#7a3e12,#c2601d)", "#e8a33d", "#e8a33d", "#ffe8c2", "#e8a33d", "none"),
    "halloween": ("#1a1023", "#ff8c1a", "#ff8c1a", "#ff8c1a", "#ff8c1a", "repeating-linear-gradient(135deg,#ff8c1a 0 6px,#111 6px 12px)"),
    "valentines": ("linear-gradient(135deg,#c9184a,#ff4d6d)", "#ffccd5", "#c9184a", "#fff", "#ff8fa3", "none"),
    "st-patricks": ("#0b6e3a", "#f5c542", "#f5c542", "#fff", "#5fd38d", "none"),
    "easter": ("linear-gradient(135deg,#ffd6e8,#cde7ff,#e2f7d0)", "#b39ddb", "#b39ddb", "#3b2a5a", "#cbb8f0", "none"),
    "mothers-day": ("linear-gradient(135deg,#f8bbd0,#e1bee7)", "#ec407a", "#ec407a", "#4a1942", "#f48fb1", "none"),
    "fathers-day": ("linear-gradient(135deg,#1b2a41,#324a5f)", "#c08a52", "#c08a52", "#f2d0a4", "#f2d0a4", "none"),
    "back-to-school": ("#f2c200", "#1d1d1d", "#f2c200", "#1d1d1d", "#f2c200", "none"),
    "festive": ("linear-gradient(135deg,#7b1e3a,#c0392b)", "#f1c40f", "#f1c40f", "#fff", "#f1c40f", "none"),
}

HOL_HEAD_JS = ("<script>(function(){var L=%s,n=new Date(),a=null;"
               "function d(s){var p=s.split(/[-T:]/);return new Date(+p[0],p[1]-1,+p[2],+(p[3]||0),+(p[4]||0));}"
               "L.forEach(function(x){if(n>=d(x[0])&&n<d(x[1]))a=x;});"
               "var h=document.currentScript.parentNode;"
               "h.className=h.className.replace(/\\s*hol-\\S+/g,'');if(a)h.className+=' hol-head hol-'+a[2];"
               "h.querySelectorAll('.hol-note').forEach(function(e){"
               "e.hidden=!(a&&e.getAttribute('data-hol-from')==a[0]);});})();</script>")

_HOL_HEAD = None


def hol_head():
    """(extra header classes, notes + script html) for the holiday logo theme."""
    global _HOL_HEAD
    if _HOL_HEAD is not None:
        return _HOL_HEAD
    today = datetime.date.today()
    items = []
    for h in holiday_configs():
        if not (h.get("link_from") and h.get("link_until")
                and today < datetime.date.fromisoformat(h["link_until"])):
            continue
        ph = h["_phase_pending"]
        if ph:  # split the window at the phase start so the header flips on that minute
            items.append((h["link_from"], ph["from"], holiday_theme(h), h.get("logo_note", "")))
            items.append((ph["from"], h["link_until"], holiday_theme({**h, **ph}),
                          ph.get("logo_note", h.get("logo_note", ""))))
        else:
            items.append((h["link_from"], h["link_until"], holiday_theme(h), h.get("logo_note", "")))
    items.sort()
    for lf, lu, th, note in items:
        if not note:
            print(f"  WARNING: holiday window {lf}..{lu} ({th}) has no logo_note; every holiday "
                  f"needs a one-line message under the logo. Add it in seasonal.json.")
    if not items:
        _HOL_HEAD = ("", "")
        return _HOL_HEAD
    active = None
    for it in items:
        if when(it[0]) <= NOW:
            active = it
    cls = f" hol-head hol-{active[2]}" if active else ""
    notes = "".join(f'<p class="hol-note" data-hol-from="{esc(lf)}"{"" if active and lf == active[0] else " hidden"}>{esc(note)}</p>'
                    for lf, lu, th, note in items if note)
    js = HOL_HEAD_JS % json.dumps([[lf, lu, th] for lf, lu, th, _ in items], separators=(",", ":"))
    _HOL_HEAD = (cls, "\n  " + notes + js)
    return _HOL_HEAD


def hol_logo_css():
    out = []
    for t, (bg, bd, ring, ink, note, band) in HOLIDAY_LOGO.items():
        out.append(f"header.hol-{t}{{--hol-bg:{bg};--hol-bd:{bd};--hol-ring:{ring};--hol-ink:{ink};"
                   f"--hol-note:{note};--hol-band:{band}}}")
    return "\n".join(out) + "\n"

def reveal_attr(window):
    """Show a link only inside its (link_from, link_until) window (YYYY-MM-DD, either may be
    None). The page stays live and in the sitemap; REVEAL_JS shows/hides the link on the day,
    and any build after that renders it plainly."""
    link_from, link_until = window if isinstance(window, tuple) else (window, None)
    today = datetime.date.today()
    if link_until and today >= datetime.date.fromisoformat(link_until):
        return " hidden"
    out = ""
    if link_from and today < datetime.date.fromisoformat(link_from):
        out += f' hidden data-show-from="{esc(link_from)}"'
    if link_until:
        out += f' data-hide-from="{esc(link_until)}"'
    return out


def render_seasonal_strip(current=None):
    pages = [(s, t, lf) for s, t, lf in seasonal_pages() if s != current]
    if not pages:
        return ""
    links = "".join(f'<a class="sub-link{seasonal_theme_class(s)}" href="{esc(s)}.html"{reveal_attr(lf)}{strip_phase_attrs(s)}>{esc(t)} <span class="arrow">&rarr;</span></a>'
                    for s, t, lf in pages)
    head = "More holiday guides" if current else "Holiday gift guides"
    return f"""
  <section class="seasonal-strip" id="gift-guides">
    <h2>{head}</h2>
    <p class="group-sub">Our top-ranked smart home picks, sorted by budget.</p>
    <div class="sub-grid flat">{links}</div>
  </section>"""


def ranked_pages(site):
    """[(proto, sub, cat)] for every ready page, ranked, in site order."""
    out = []
    for proto in site["protocols"]:
        for sub in proto["subs"]:
            if sub.get("ready"):
                cat = load(f"pages/{sub['slug']}.json")
                rank_products(cat)
                out.append((proto, sub, cat))
    return out


def family_order(pages):
    order = []
    for _p, _s, cat in pages:
        if cat.get("family") not in order:
            order.append(cat.get("family"))
    return order


def render_pick_card(p, cat, sub, site, label=None, note=""):
    url = amazon_url(site, p["asin"])
    tag = f'<span class="badge {esc(label[1])}">{esc(label[0])}</span>' if label else ""
    return f"""
    <article class="card pick-card" id="{esc(sub['slug'])}">
      <div class="card-head">
        <div class="card-img"><img src="{esc(thumb(p['image']))}" alt="{esc(p['name'])}" loading="lazy"></div>
        <div class="card-title">
          {best_of.ribbons(p['asin'])}
          <div class="badges">{tag}</div>
          <div class="brand">{esc(sub['title'])} &middot; {esc(p['brand'])}</div>
          <h3>{esc(p['brand'])} {esc(p['model'])}</h3>
          <div class="rate">{stars(p['rating'])} <b>{p['rating']}</b> <span class="muted">{p['reviews_count']:,} reviews &middot; score {p['score']}/100</span></div>
          <div class="works">Works with: {sys_icons(p['systems'], p.get('systems_label', 'Standalone'))}</div>
        </div>
        <div class="card-buy">
          <div class="price">{money(p['price'])}</div>{unit_note(p)}
          <a class="btn" href="{url}" target="_blank" rel="sponsored nofollow noopener">Check today's price</a>
          <div class="tiny muted">{note}</div>
        </div>
      </div>
      <p class="verdict">{esc(p['verdict'])}</p>
      <p class="tiny"><a class="pick-more" href="{esc(sub['slug'])}.html#{esc(p['asin'])}">Ranked #{p['rank']} of {len(cat['products'])} on our {esc(sub['title'])} page &rarr;</a></p>
    </article>"""


def render_faq(items):
    return "".join(f"<details><summary>{esc(g['q'])}</summary><p>{esc(g['a'])}</p></details>" for g in items)


def write_hub(site, cfg, body, dates, extra=None, image=None):
    base = base_url(site)
    canonical = f"{base}/{cfg['slug']}.html" if base else ""
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}}
        for q in cfg.get("faq", [])]}
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": site["brand"], "item": f"{base}/"},
        {"@type": "ListItem", "position": 2, "name": cfg["title"], "item": canonical}]}
    updated = max(dates) if dates else site["updated"]
    sd = jsonld(*[x for x in (crumbs, extra, faq) if x])
    (OUT / f"{cfg['slug']}.html").write_text(
        page(site, f"{cfg['title']} | {site['brand']}", body, description=cfg["subtitle"],
             canonical=canonical, structured_data=sd, updated=updated,
             noindex=bool(cfg.get("noindex")), image=image), encoding="utf-8")
    return canonical, updated


def gift_pick(pages, family, lo, hi, min_reviews, min_rating=0, used=(), skip_pages=(), skip_asins=()):
    """Best-scoring product in [lo, hi] across every page in the family, skipping ASINs
    already picked for another family (kits show up on more than one page)."""
    pool = []
    for proto, sub, cat in pages:
        if cat.get("family") != family or sub["slug"] in skip_pages:
            continue
        for p in cat["products"]:
            if (lo <= p["price"] <= hi and p["reviews_count"] >= min_reviews and p["rating"] >= min_rating
                    and p["asin"] not in used and p["asin"] not in skip_asins and p["brand"].lower() not in ("generic", "unbranded")):
                pool.append((p["score"], p["reviews_count"], p, cat, sub))
    if not pool:
        return None
    pool.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return pool[0][2:]


def splurge_pick(pages, family, min_reviews, min_rating, window, used=(), skip_pages=(), skip_asins=()):
    """Money-no-object pick: among the family's top scorers (within `window` points of the best
    score, rating and review minimums met), the most premium product (highest price per item)."""
    pool = []
    for proto, sub, cat in pages:
        if cat.get("family") != family or sub["slug"] in skip_pages:
            continue
        for p in cat["products"]:
            if (p["reviews_count"] >= min_reviews and p["rating"] >= min_rating and p["asin"] not in used
                    and p["asin"] not in skip_asins and p["brand"].lower() not in ("generic", "unbranded")):
                pool.append((p, cat, sub))
    if not pool:
        return None
    best = max(p["score"] for p, _c, _s in pool)
    top = [x for x in pool if x[0]["score"] >= best - window]
    # per item, so a 6-pack of sensors doesn't win on size; whole-kit families (a mesh system, an alarm kit) by kit price
    whole = family in SEASONAL.get("splurge_kit_families", [])
    top.sort(key=lambda x: (x[0]["price"] if whole else unit_price(x[0]), x[0]["score"]), reverse=True)
    return top[0]


def gift_picks(pages, cfg):
    if cfg.get("pick") == "splurge":
        out, used = [], set()
        for fam in family_order(pages):
            pick = splurge_pick(pages, fam, cfg.get("min_reviews", 0), cfg.get("min_rating", 0), cfg.get("score_window", 10),
                                used, set(SEASONAL.get("gift_skip_pages", [])), set(SEASONAL.get("gift_skip_asins", [])))
            if pick:
                used.add(pick[0]["asin"])
                out.append(pick)
        return out
    lo, hi = cfg.get("min_price", 0), cfg["max_price"]
    out, used = [], set()
    for fam in family_order(pages):
        pick = gift_pick(pages, fam, lo, hi, cfg.get("min_reviews", 0), cfg.get("min_rating", 0), used,
                         set(SEASONAL.get("gift_skip_pages", [])), set(SEASONAL.get("gift_skip_asins", [])))
        if pick:
            used.add(pick[0]["asin"])
            out.append(pick)
    return out


def build_gift_page(site, cfg, pages):
    picks = gift_picks(pages, cfg)
    dates = [cat["data_captured"] for _p, cat, _s in picks]
    cards = "".join(
        f'<h2 class="pick-family">{esc(cat.get("family_title", ""))}</h2>'
        + render_pick_card(p, cat, sub, site, note=f"price on {esc(cat['data_captured'])}")
        for p, cat, sub in picks)
    span = (f"between {esc(min(dates))} and {esc(max(dates))}" if dates and min(dates) != max(dates)
            else f"on {esc(dates[0])}" if dates else "")
    body = f"""
  {render_quicknav(site["protocols"], compact=True)}
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; {esc(cfg['label'])}</nav>
  <section class="lead">
    <h1>{esc(cfg['title'])}</h1>
    <p class="sub">{esc(cfg['subtitle'])}</p>
    <p class="intro">{esc(cfg['intro'])}</p>
    <p class="muted tiny">{len(picks)} gifts, one per device type{', priciest first' if cfg.get('pick') == 'splurge' and cfg.get('sort_by_price') else ''}. Prices were captured from Amazon {span} and change often, so check the live price before you buy.</p>
  </section>
  <section id="gifts">{cards}</section>
  <section class="guide" id="guide"><h2>Gift-buying questions</h2>{render_faq(cfg.get('faq', []))}</section>
  {render_seasonal_strip(cfg['slug'])}"""
    base = base_url(site)
    items = {"@context": "https://schema.org", "@type": "ItemList", "name": cfg["title"],
             "numberOfItems": len(picks), "itemListElement": [
                 {"@type": "ListItem", "position": i, "name": f"{p['brand']} {p['model']}",
                  "url": f"{base}/{sub['slug']}.html#{p['asin']}"} for i, (p, _c, sub) in enumerate(picks, 1)]}
    print(f"  {cfg['slug']}: {len(picks)} gifts")
    return write_hub(site, cfg, body, dates, items, picks[0][0]["image"] if picks else None)


def long_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d:%A, %B} {d.day}, {d.year}"


def page_overall_budget(cat):
    by = {p["asin"]: p for p in cat["products"]}

    def holder(rule_type):
        # Match on the award's rule, not its card color: "kind" is also used to style awards
        # such as Most Popular or Best for Ring Alarm, which are not budget picks.
        return next((by[a["asin"]] for a in cat.get("awards", [])
                     if a.get("rule", {}).get("type") == rule_type and a["asin"] in by), None)

    ov, bu = holder("overall"), holder("budget")
    ranked = sorted(cat["products"], key=lambda p: p["rank"])
    return ov or (ranked[0] if ranked else None), bu


def holiday_price(p, cat):
    """(pick, date): the pick with data/holiday-prices.json numbers when that check is newer than
    the page's own capture (research/holiday_picks.py re-reads just the award listings)."""
    hp = HOLIDAY_PRICES.get(p["asin"]) if p else None
    own = cat["data_captured"]
    if not hp or hp["checked"] < own or (hp["checked"] == own and hp["price"] != p.get("price")):
        return p, own
    if hp["checked"] == own:  # the same morning's check: page numbers stand, the list price applies
        return ({**p, "list_price": hp["list_price"]} if hp.get("list_price") else p), own
    q = {**p, "price": hp["price"], "rating": hp["rating"], "reviews_count": hp["reviews_count"]}
    return ({**q, "list_price": hp["list_price"]} if hp.get("list_price") else q), hp["checked"]


def list_note(p):
    """' · Amazon list price $X (N% off)' for a holiday card, when that check had a List Price above
    the price shown; else ''. The percentage is worked out from the two prices on the card."""
    lp, price = p.get("list_price"), p.get("price")
    if not isinstance(lp, (int, float)) or not isinstance(price, (int, float)) or lp <= price:
        return ""
    return f" &middot; Amazon list price {money(lp)} ({round((lp - price) / lp * 100)}% off)"


TYPICAL_DAYS = 90  # how far back a holiday card's "typical" price looks


def typical_price(asin, before):
    """Median of our price checks in the TYPICAL_DAYS before `before` (the holiday page's
    link_from, when early deals start), so a holiday card compares against what a pick usually
    sells for, not a price already cut for the sale. None with fewer than 2 checks in that window."""
    lo = (datetime.date.fromisoformat(before) - datetime.timedelta(days=TYPICAL_DAYS)).isoformat()
    pts = sorted(v for d, v in PRICE_HISTORY.get(asin, [])
                 if lo <= d < before and isinstance(v, (int, float)) and v > 0)
    if len(pts) < 2:
        return None
    m = len(pts) // 2
    return pts[m] if len(pts) % 2 else round((pts[m - 1] + pts[m]) / 2, 2)


def short_day(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def holiday_note(p, day, before):
    """Small line under a holiday card's price: when it was checked, and the typical price before
    the sale started (with how far below it the price already is)."""
    note = f"price on {esc(day)}"
    t = typical_price(p["asin"], before)
    price = p.get("price")
    if t is not None and isinstance(price, (int, float)):
        note += f" &middot; typical before {short_day(before)}: {money(t)}"
        if price <= t * 0.95:
            note += f" ({round((t - price) / t * 100)}% lower now)"
    return note + list_note(p)


def build_holiday(site, cfg, pages):
    before = cfg["link_from"]  # early deals start about when the page goes visible
    rows, dates, sections = [], [], []
    for fam in family_order(pages):
        cards, fam_title = [], ""
        for proto, sub, cat in pages:
            if cat.get("family") != fam:
                continue
            fam_title = cat.get("family_title", "")
            ov, bu = page_overall_budget(cat)
            if not ov:
                continue
            ov, day = holiday_price(ov, cat)
            if bu:
                bu = ov if bu["asin"] == ov["asin"] else holiday_price(bu, cat)[0]
            dates.append(day)
            rows.append((sub, ov, bu))
            cards.append(render_pick_card(ov, cat, sub, site, ("Best Overall", "overall"),
                                          holiday_note(ov, day, before)))
        if cards:
            sections.append(f'<h2 class="pick-family">{esc(fam_title)}</h2>{"".join(cards)}')
    fallback = []

    def typical_cell(p):
        t = typical_price(p["asin"], before)
        if t is None:
            fallback.append(p["asin"])
            return f"{money(p['price'])}*"
        return money(t)

    table = "".join(
        f'<tr><td><a href="#{esc(sub["slug"])}">{esc(sub["title"])}</a></td>'
        f'<td>{esc(ov["brand"])} {esc(ov["model"])}</td><td>{typical_cell(ov)}</td>'
        f'<td>{(esc(bu["brand"]) + " " + esc(bu["model"])) if bu and bu is not ov else "&mdash;"}</td>'
        f'<td>{typical_cell(bu) if bu and bu is not ov else "&mdash;"}</td></tr>'
        for sub, ov, bu in rows)
    star = (" * Too few checks before then, so this is the latest price."
            if fallback else "")
    key_dates = " ".join(f"<b>{esc(k['label'])}:</b> {long_date(k['date'])}." for k in cfg["key_dates"])
    body = f"""
  {render_quicknav(site["protocols"], compact=True)}
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; <span{phase_attrs(cfg, text=phase_value(cfg, 'label'))}>{esc(cfg['label'])}</span></nav>
  <section class="lead">
    <h1{phase_attrs(cfg, text=phase_value(cfg, 'title'), doc=f"{phase_value(cfg, 'title')} | {site['brand']}")}>{esc(cfg['title'])}</h1>
    <p class="sub"{phase_attrs(cfg, text=phase_value(cfg, 'subtitle'))}>{esc(cfg['subtitle'])}</p>
    <p class="intro"{phase_attrs(cfg, text=phase_value(cfg, 'intro'))}>{esc(cfg['intro'])}</p>
  </section>
  <section class="guide">
    <h2>Key dates</h2>
    <p>{key_dates} {esc(cfg.get('dates_note', ''))}
    Every button below opens the live Amazon listing,
    so you see today's price next to the typical price we recorded.</p>
  </section>
  <section id="price-to-beat">
    <h2>Price-to-beat cheat sheet</h2>
    <p class="swipe-hint">Swipe the table sideways to see every column.</p>
    <div class="tablewrap"><table class="ptable"><thead><tr><th>Page</th><th>Best Overall</th><th>Typical</th>
      <th>Best Budget</th><th>Typical</th></tr></thead><tbody>{table}</tbody></table></div>
    <p class="tiny muted">"Typical" is the middle of our Amazon price checks in the {TYPICAL_DAYS} days
    before {short_day(before)}, before the early deals. The cards show the latest price we saw
    ({esc(min(dates))} to {esc(max(dates))}). If the <span{phase_attrs(cfg, text=phase_value(cfg, 'deal_name'))}>{esc(cfg['deal_name'])}</span> price is at or above
    the typical price, it isn't a deal.{star}</p>
  </section>
  <section id="picks">{"".join(sections)}</section>
  <section class="guide" id="guide"><h2{phase_attrs(cfg, text=phase_value(cfg, 'faq_heading'))}>{esc(cfg['faq_heading'])}</h2>{render_faq(cfg.get('faq', []))}</section>
  {render_seasonal_strip(cfg['slug'])}"""
    print(f"  {cfg['slug']}: {len(rows)} pages (on-site links {cfg.get('link_from')} to {cfg.get('link_until')})")
    return write_hub(site, cfg, body, dates)


def build_best_of(site, today):
    """Best of 2026 table (best_of.py). noindex and unlinked until best_of.REVEAL_DATE; returns the
    sitemap entry (url, lastmod) once public, else None."""
    rows = best_of.rows_for_page(site)  # the freeze itself is `python best_of.py freeze`
    live = {sub["slug"] for proto in site["protocols"] for sub in proto["subs"] if sub.get("ready")}
    public = best_of.is_public(today)

    def cat_cell(r):
        return (f'<a href="{esc(r["slug"])}.html">{esc(r["category"])}</a>' if r["slug"] in live
                else esc(r["category"]))

    def as_of(iso):
        d = datetime.date.fromisoformat(iso)
        return f"{d:%b} {d.day}"

    table = "".join(
        f'<tr id="{best_of.row_id(r)}"><td>{cat_cell(r)}</td><td>{best_of.ribbon(r, link=False, category=False)}</td><td>{esc(r["title"])}</td>'
        f'<td>{money(r["price"])}<br><span class="tiny muted">as of {as_of(r["price_date"])}</span></td>'
        f'<td>{r["rating"]}</td><td>{r["reviews_count"]:,}</td>'
        f'<td><a class="btn" href="{amazon_url(site, r["asin"])}" target="_blank" rel="sponsored nofollow noopener">View on Amazon</a></td>'
        f'<td>{best_of.badge_cell(r, site["brand"], base_url(site))}</td></tr>'
        for r in rows)
    locked = best_of.frozen_on()
    lock_note = (f"These picks were locked on {datetime.date.fromisoformat(locked):%B} "
                 f"{datetime.date.fromisoformat(locked).day}, {locked[:4]}." if locked else
                 "The picks lock on December 31, 2026. Until then this table follows each page's current awards.")
    body = f"""
  {render_quicknav(site["protocols"], compact=True)}
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; Best of 2026</nav>
  <section class="lead">
    <h1>Best of 2026</h1>
    <p class="sub">Every review page's Best Overall, Best Budget and premium pick for 2026.</p>
    <p class="intro">{lock_note} Prices are re-checked on Amazon regularly; each one shows the date it was last checked.</p>
  </section>
  <section id="best-of-2026">
    <p class="swipe-hint">Swipe the table sideways to see every column.</p>
    <div class="tablewrap"><table class="ptable"><thead><tr><th>Page</th><th>Award</th><th>Product</th>
      <th>Current price</th><th>Rating</th><th>Reviews</th><th>Link</th><th>Badge</th></tr></thead><tbody>{table}</tbody></table></div>
  </section>"""
    base = base_url(site)
    url = f"{base}/{best_of.SLUG}.html"
    updated = max((r["price_date"] for r in rows), default=site["updated"])
    (OUT / f"{best_of.SLUG}.html").write_text(
        page(site, f"Best of 2026 | {site['brand']}", body,
             description="Every review page's Best Overall, Best Budget and premium pick for 2026.",
             canonical=url if base else "", updated=updated, noindex=not public), encoding="utf-8")
    return (url, updated) if public else None


def render_best_of_link():
    """Home-page link to the Best of 2026 table, hidden until best_of.REVEAL_DATE (REVEAL_JS shows it on the day)."""
    return (f'<section class="seasonal-strip"{reveal_attr((best_of.REVEAL_DATE, None))}>'
            '<h2>Best of 2026</h2><p class="group-sub">Every review page&rsquo;s 2026 award winners in one table.</p>'
            f'<div class="sub-grid flat"><a class="sub-link" href="{best_of.SLUG}.html">See the Best of 2026 <span class="arrow">&rarr;</span></a></div></section>')


def build_seasonal(site):
    """Build enabled seasonal pages; returns [(url, lastmod)] for the sitemap (noindex pages left out)."""
    pages = ranked_pages(site)
    urls = []
    for g in SEASONAL.get("gifts", []):
        if g.get("enabled"):
            u = build_gift_page(site, g, pages)
            if not g.get("noindex"):
                urls.append(u)
    for h in holiday_configs():
        u = build_holiday(site, h, pages)
        if not h.get("noindex"):
            urls.append(u)
    return urls


# --------------------------------------------------------------------------- product-type pages
# One page per device family (light switches, locks, ...) that puts every product from every
# protocol page into a single table, filterable by protocol and smart home system.

def family_display(title):
    """'Light switches' -> 'Smart Light Switches'; 'Smart plugs' -> 'Smart Plugs'."""
    words = title.split()
    small = {"and", "or", "of"}
    keep = {"CO"}
    out = [w if w in keep else (w.lower() if w.lower() in small and i else w[0].upper() + w[1:]) for i, w in enumerate(words)]
    out = ["-".join(p[:1].upper() + p[1:] for p in w.split("-")) if "-" in w else w for w in out]  # In-Wall
    t = " ".join(out)
    return t if "smart" in t.lower().split() else f"Smart {t}"


def family_slug(title):
    # Slugs are live URLs: keep the original rule (always prefixed unless it starts with "smart").
    t = title.strip()
    return re.sub(r"[^a-z0-9]+", "-", (t if t.lower().startswith("smart") else f"smart {t}").lower()).strip("-")


def family_index(site):
    """[(family, display_title, slug, [(proto, sub)])] in site order, ready pages only."""
    fams = {}
    order = []
    for proto in site["protocols"]:
        for sub in proto["subs"]:
            if sub.get("ready") and sub.get("family"):
                if sub["family"] not in fams:
                    fams[sub["family"]] = []
                    order.append(sub["family"])
                fams[sub["family"]].append((proto, sub))
    out = []
    for fam in order:
        title = load(f"pages/{fams[fam][0][1]['slug']}.json").get("family_title", fam)
        out.append((fam, family_display(title), family_slug(title), fams[fam]))
    return out


def render_proto_diff(protocols):
    cards = "".join(
        f'''<div class="diff-card">
      <div class="diff-head"><b>{esc(p["name"])}</b> <span class="tiny muted">{esc(p["facts"].get("band", ""))}</span></div>
      <div class="pc">
        <div class="pros"><h4>Pros</h4><ul>{"".join(f"<li>{esc(x)}</li>" for x in p["pros"])}</ul></div>
        <div class="cons"><h4>Cons</h4><ul>{"".join(f"<li>{esc(x)}</li>" for x in p["cons"])}</ul></div>
      </div>
      <p class="verdict"><b>Our take:</b> {esc(p["verdict"])}</p>
    </div>'''
        for p in protocols)
    return f"""
  <details class="proto-diff">
    <summary>How do these protocols differ? <span class="muted">Show the pros and cons</span></summary>
    {cards}
    <p class="tiny"><a href="./#compare">See the full protocol comparison on the home page &rarr;</a></p>
  </details>"""


FAMILY_JS = """(function(){
  var boxes=[].slice.call(document.querySelectorAll('input[name=f-proto]')), sys=document.getElementById('f-sys'), sort=document.getElementById('f-sort');
  var wob=[].slice.call(document.querySelectorAll('input[name=f-wo]'));
  var body=document.getElementById('fam-body'), count=document.getElementById('f-count');
  var rows=[].slice.call(body.querySelectorAll('tr'));
  function apply(){
    var on=boxes.filter(function(b){return b.checked;});
    var picked=on.map(function(b){return b.value;}), s=sys.value, shown=0;
    var sum=document.getElementById('f-proto-sum');
    if(sum) sum.textContent = !on.length ? 'All protocols' : on.length===1 ? on[0].dataset.name : on.length+' protocols';
    rows.forEach(function(r){
      var rp=' '+r.dataset.protos+' ';
      var okP=!picked.length||picked.some(function(v){return rp.indexOf(' '+v+' ')>=0;});
      var ok=okP&&(!s||(' '+r.dataset.systems+' ').indexOf(' '+s+' ')>=0)&&woOK(r,wob);
      r.hidden=!ok; if(ok&&!r.classList.contains('avoid-row')) shown++;
    });
    count.textContent=shown+' of '+rows.filter(function(r){return !r.classList.contains('avoid-row');}).length+' products';
  }
  function order(){
    var k=sort.value;
    var sorted=rows.slice().sort(function(a,b){
      if(a.classList.contains('avoid-row')!==b.classList.contains('avoid-row')) return a.classList.contains('avoid-row')?1:-1;
      var x=+a.dataset[k], y=+b.dataset[k];
      return (k==='price'||k==='unit')? x-y : y-x;
    });
    sorted.forEach(function(r){body.appendChild(r);});
  }
  boxes.forEach(function(b){b.addEventListener('change',apply);}); sys.addEventListener('change',apply);
  wob.forEach(function(b){b.addEventListener('change',apply);}); woInit(wob);
  var clr=document.getElementById('f-proto-clear');
  if(clr) clr.addEventListener('click',function(){boxes.forEach(function(b){b.checked=false;});apply();});
  var dd=document.getElementById('f-proto-dd');
  if(dd) document.addEventListener('click',function(e){ if(dd.open && !dd.contains(e.target)) dd.open=false; });
  sort.addEventListener('change',function(){order();apply();});
  var q=new URLSearchParams(location.search);
  if(q.get('protocol')){ var want=q.get('protocol').split(','); boxes.forEach(function(b){b.checked=want.indexOf(b.value)>=0;}); }
  if(q.get('system')) sys.value=q.get('system');
  apply();
})();"""


def build_family_page(site, fam, title, slug, members):
    protos_here = []
    for proto, _sub in members:
        if proto not in protos_here:
            protos_here.append(proto)
    items = {}
    avoids = []
    dates = []
    for proto, sub in members:
        cat = load(f"pages/{sub['slug']}.json")
        rank_products(cat)
        dates.append(cat["data_captured"])
        for p in cat["products"]:
            it = items.setdefault(p["asin"], {"p": p, "protos": [], "pages": []})
            if proto["slug"] not in [x["slug"] for x in it["protos"]]:
                it["protos"].append(proto)
            it["pages"].append((sub, p["rank"], len(cat["products"])))
            # a product on several protocol pages works without X if any of its pages says so
            it.setdefault("ok", set()).update(req_ok(sub["slug"], p["asin"]).split())
        for a in cat.get("avoid", []):
            a["_ok"] = req_ok(sub["slug"], a["asin"])
            avoids.append((a, proto, sub))
    for it in items.values():
        it["p"]["_ok"] = " ".join(sorted(it["ok"]))
    ranked = sorted(items.values(), key=lambda it: (-it["p"]["score"], -it["p"]["reviews_count"]))
    sys_order = [s for s in SYSTEM_NAMES]

    def row(p, protos, link, extra_cls="", note=""):
        proto_chips = " ".join(f'<span class="chip">{esc(x["name"])}</span>' for x in protos)
        return (f'<tr class="{extra_cls}" data-protos="{esc(" ".join(x["slug"] for x in protos))}" '
                f'data-systems="{esc(" ".join(p.get("systems", [])))}" data-ok="{esc(p.get("_ok", ""))}" data-score="{p.get("score", 0)}" '
                f'data-price="{p["price"]}" data-unit="{unit_price(p):.2f}" data-rating="{p["rating"]}" data-reviews="{p["reviews_count"]}">'
                f'<td><a href="{esc(link)}">{esc(p["brand"])} {esc(p["model"])}</a>{note}</td>'
                f'<td>{proto_chips}</td><td>{money(p["price"])}{unit_note(p)}</td><td class="c">{p["rating"]}</td>'
                f'<td class="c">{p["reviews_count"]:,}</td>'
                f'<td>{sys_icons(p.get("systems", []), p.get("systems_label", "Standalone"))}</td>'
                f'<td class="c"><b>{p.get("score", "&mdash;") if not extra_cls else "AVOID"}</b></td>'
                f'<td><a class="btn btn-sm" href="{amazon_url(site, p["asin"])}" target="_blank" rel="sponsored nofollow noopener">Amazon</a></td></tr>')

    rows = []
    for it in ranked:
        sub, rank, n = it["pages"][0]
        rows.append(row(it["p"], it["protos"], f'{sub["slug"]}.html#{it["p"]["asin"]}'))
    for a, proto, sub in avoids:
        rows.append(row(a, [proto], f'{sub["slug"]}.html#avoid-{a["asin"]}', "avoid-row",
                        f'<div class="tiny avoid-note">{esc(a.get("flag", ""))}</div>'))
    proto_links = "".join(f'<a class="sub-link" href="{esc(sub["slug"])}.html">{esc(sub["title"])} <span class="arrow">&rarr;</span></a>'
                          for _proto, sub in members)
    proto_opts = "".join(f'<label class="ms-opt"><input type="checkbox" name="f-proto" value="{esc(p["slug"])}" data-name="{esc(p["name"])}"> {esc(p["name"])}</label>'
                         for p in protos_here)
    sys_opts = "".join(f'<option value="{esc(s)}">{esc(SYSTEM_NAMES[s])}</option>' for s in sys_order)
    multi = len(protos_here) > 1
    fam_updated = max(load(f"pages/{s['slug']}.json").get("updated", "2026-10-04") for _p, s in members)
    h1 = f"{title} Compared Across Every Protocol" if multi else f"{title}: Every Pick We Rank"
    noun = title.lower().replace("smart ", "", 1)
    n_items = len(ranked)
    intro = (f"All {n_items} {noun} we rank, from {len(members)} review pages, in one table. "
             f"Filter by the smart home system you use or by protocol, then open a product to see its full review."
             if multi else
             f"All {n_items} {noun} we rank, in one table you can filter by smart home system. "
             f"Open a product to see its full review.")
    body = f"""
  {render_quicknav(site["protocols"], compact=True)}
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; {esc(title)}</nav>
  <section class="lead">
    <h1>{esc(h1)}</h1>
    {render_updated(fam_updated)}
    <p class="intro">{esc(intro)}</p>
  </section>
  <section class="fam-protos">
    <h2 class="h-small">{esc(title)} by protocol</h2>
    <div class="sub-grid flat">{proto_links}</div>
    {render_proto_diff(protos_here)}
  </section>
  <section id="all">
    <h2>All {esc(noun)}</h2>
    <div class="fam-filters">
      <div class="ms-field"{'' if multi else ' hidden'}>
        <span class="ms-label">Protocol</span>
        <details class="ms" id="f-proto-dd">
          <summary id="f-proto-sum">All protocols</summary>
          <div class="ms-panel">{proto_opts}
            <button type="button" class="linkish" id="f-proto-clear">Clear all</button>
          </div>
        </details>
      </div>
      <label>Works with <select id="f-sys"><option value="">Any system</option>{sys_opts}</select></label>
      <label>Sort by <select id="f-sort"><option value="score">Score</option><option value="rating">Rating</option><option value="reviews">Reviews</option><option value="price">Price (low to high)</option><option value="unit">Price per item</option></select></label>
      <span class="muted tiny" id="f-count"></span>
    </div>
    {render_without("f", [it["p"].get("_ok", "") for it in ranked])}
    <p class="swipe-hint">Swipe the table sideways to see every column.</p>
    <div class="tablewrap"><table class="ptable fam-table"><thead><tr><th>Product</th><th>Protocol</th><th>Price</th><th>Rating</th>
      <th>Reviews</th><th>Works with</th><th>Score</th><th>Link</th></tr></thead>
      <tbody id="fam-body">{"".join(rows)}</tbody></table></div>
    <p class="tiny muted legend">Scores come from each product's protocol page, where it was ranked against devices on the same protocol. Red rows are the picks we tell you to avoid. Prices captured from Amazon between {esc(min(dates))} and {esc(max(dates))}.</p>
  </section>
  <script>{WO_JS}{FAMILY_JS}</script>"""
    base = base_url(site)
    url = f"{base}/{slug}.html" if base else ""
    il = {"@context": "https://schema.org", "@type": "ItemList", "name": h1, "numberOfItems": len(ranked),
          "itemListElement": [{"@type": "ListItem", "position": i, "name": f'{it["p"]["brand"]} {it["p"]["model"]}',
                               "url": f'{base}/{it["pages"][0][0]["slug"]}.html#{it["p"]["asin"]}'} for i, it in enumerate(ranked, 1)]}
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": site["brand"], "item": f"{base}/"},
        {"@type": "ListItem", "position": 2, "name": title, "item": url}]}
    (OUT / f"{slug}.html").write_text(
        page(site, f"{h1} | {site['brand']}", body, description=intro, canonical=url,
             structured_data=jsonld(crumbs, il), updated=nice_date(fam_updated)), encoding="utf-8")
    return url, max(dates)


def build_family_pages(site):
    urls = []
    for fam, title, slug, members in family_index(site):
        urls.append(build_family_page(site, fam, title, slug, members))
    print(f"  {len(urls)} product-type pages")
    return urls


def site_stats(site):
    """Counts for the trust pages, from the pages that are live."""
    asins, cats, captured = set(), 0, set()
    for proto in site["protocols"]:
        for sub in proto["subs"]:
            if sub.get("ready"):
                cat = load(f"pages/{sub['slug']}.json")
                cats += 1
                captured.add(cat["data_captured"])
                asins.update(p["asin"] for p in cat["products"] + cat["avoid"])
    lo, hi = min(captured), max(captured)
    span = nice_date(lo) if lo == hi else f"{nice_date(lo)} to {nice_date(hi)}"
    return {"products": len(asins), "pages": cats, "systems": len(SYSTEM_NAMES),
            "protocols": len(site["protocols"]), "span": span}


def stat_box(s):
    return f"""<div class="stat-box">
      <div><b>{s['products']:,}</b><span>products ranked</span></div>
      <div><b>{s['pages']}</b><span>review pages</span></div>
      <div><b>{s['protocols']}</b><span>protocols</span></div>
      <div><b>{s['systems']}</b><span>smart home systems mapped</span></div>
    </div>"""


def build_trust_pages(site):
    s = site_stats(site)
    base = base_url(site)
    today = site["updated"]  # newest capture on the site, so a rebuild on a quiet day changes nothing
    w = {"rating": 45, "reviews": 30, "features": 25}
    method = f"""
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; How we rank</nav>
  <section class="lead prose">
    <h1>How we rank smart home gear</h1>
    <p class="intro">Every ranking on {esc(site['brand'])} comes from the same process: pull the listings, read them, score them with one formula, and show the formula. Nobody pays to be listed, and no manufacturer sees a page before it goes up.</p>
    {stat_box(s)}
    <p class="muted tiny">Amazon data on the live pages was captured {esc(s['span'])}. Each page shows its own date under the headline.</p>
  </section>
  <section class="prose">
    <h2>Where the data comes from</h2>
    <p>For each page we search Amazon for that device type and protocol, then open every candidate listing and record its title, price, star rating, review count, the "bought in past month" line when Amazon shows one, the seller, and the full feature bullets. Those numbers come straight from the listing on the capture date. We don't edit them, and they drift as Amazon updates prices and reviews.</p>
    <p>A listing only makes the page if its own bullets back up the protocol. A plug that says "Matter" in an ad image but not in the listing text doesn't go on the Matter page.</p>
    <h2>We don't test products by hand</h2>
    <p>We don't install each device in a lab. Our rankings combine what thousands of buyers report (the rating and how many people left one) with a check of each listing's specs against what matters for that protocol. This page explains exactly what we do instead.</p>
    <h2>The score</h2>
    <p>Every product gets a score out of 100:</p>
    <ul>
      <li><b>{w['rating']}%</b> customer rating: the Amazon star rating out of 5.</li>
      <li><b>{w['reviews']}%</b> review volume: the number of ratings on a log scale, with full credit at {listing_age.FULL_CREDIT} ratings (lower on a few niche pages). Past that, more reviews add nothing, so between well-proven products the rating and features decide. The log scale means going from 10 to 100 reviews counts as much as going from 1,000 to 10,000. Newer listings get credit for having had less time to collect reviews: if a product has been on Amazon for under two years and has at least 30 reviews, its count is scaled up by 24 divided by its age in months (a one-year-old listing's reviews count double), never more than double. Older listings keep their count as is. We use Amazon's &ldquo;Date First Available&rdquo; when the listing shows it; most don't, so we estimate the date from the product's Amazon ID, which Amazon assigns in roughly date order (checked against {len(listing_age.load_dates()):,} listings with a known date, the estimate is usually within two months).</li>
      <li><b>{w['features']}%</b> features: a short checklist for that page (for example 800 Series chip, Long Range, and 3-way support on Z-Wave switches). Each item has a weight, and the weights are the same for every product on the page.</li>
    </ul>
    <p>Scores only compare products on the same page. An 80 on the Zigbee switch page and an 80 on the Wi-Fi bulb page don't mean the same thing. On the product-type pages, which mix protocols, each product keeps the score it earned on its own protocol page.</p>
    <h2>Awards come from the scores</h2>
    <p>Nobody picks the award winners by hand. Each award is a rule, and the product that fits the rule with the highest score wins it:</p>
    <ul>
      <li><b>Best Overall</b> is the highest score among products with at least 4.0 stars from at least 30 reviews, so a long feature list can't carry a poorly rated or barely reviewed product to the top award. If nothing on the page clears both, it goes to the highest score.</li>
      <li><b>Best Budget</b> is the highest score among the cheapest third of the page, by price per item. <b>Best Premium</b> is the same for the priciest third.</li>
      <li>Awards for a feature or a system, such as Best Outdoor or Best for Apple Home, go to the highest score among the products with that feature or that work with that system.</li>
      <li>Most Popular goes to the most Amazon reviews, Best Rated to the highest star rating, and Most Features to the most of the page's scored features.</li>
    </ul>
    <p>A product holds one award at most, so the next award goes to the best product that hasn't won one yet. Ties go to the product with more reviews. Awards move on their own when the numbers change, and each award card shows the figures behind it.</p>
    <p>The <a href="best-of-2026.html">Best of 2026</a> ribbons are separate and permanent. They were locked on December 31, 2026, and a winner keeps its ribbon whatever its score does later. Each ribbon names the award and the page it was won on.</p>
    <h2>Avoid picks</h2>
    <p>A product lands in "the one to avoid" only for a concrete problem we can point to in the listing, and we quote it. Past examples: a title naming one model while the bullets describe another, an import model that won't work on US power or apps, a reseller charging far more than retail, and a camera that does nothing until you pay for a plan. Being new or having few reviews isn't enough on its own.</p>
    <h2>Works with</h2>
    <p>The Works with column shows which smart home systems can control a product, either directly or through a hub the listing says you need. We follow the listing first, then these rules for the protocol:</p>
    <ul>
      <li>Matter devices work with Apple Home, Google Home, Alexa, SmartThings, Home Assistant, Hubitat, and Homey, given a Matter controller (and a Thread border router for Matter over Thread).</li>
      <li>Z-Wave devices work with Home Assistant, SmartThings, Hubitat, and Homey. Alexa, Google, and Apple can't talk to Z-Wave.</li>
      <li>Zigbee 3.0 devices work with Home Assistant, SmartThings, Hubitat, Homey, and Echo speakers that have a built-in Zigbee hub.</li>
      <li>Brand-app devices (Wi-Fi and Bluetooth) get the systems their listing names, plus Home Assistant when it has an official integration for that brand.</li>
    </ul>
    <h2>The "Must work without" filters</h2>
    <p>Tables and the picker on the home page can hide products that need something you don't have:</p>
    <ul>
      <li><b>Neutral wire:</b> only switches, dimmers, outlets, relays, and fan controls whose listing says no neutral is needed. When a listing contradicts itself, we go with the title.</li>
      <li><b>Hub:</b> hides anything that needs a separate hub, bridge, gateway, or Thread border router to work. Z-Wave, Zigbee, Thread, and Lutron devices always do. Kits that include their hub count as hub-free, and so do Bluetooth devices you control from your phone.</li>
      <li><b>Subscription:</b> hides products whose main job needs a paid plan. For cameras and doorbells that includes saving recordings. Optional extras, like a router's security add-on, don't count.</li>
    </ul>
    <h2>Gift guides and deal pages</h2>
    <p>Gift picks come from the same rankings: the best-scoring product in each device type within the price limit, with at least 100 reviews and 4.2 stars. Accessories like replacement sensors and USB sticks are left out.</p>
    <h2>Updates and corrections</h2>
    <p>Each page shows when it was last updated and when its Amazon prices were checked. When we refresh a page, a "What changed" note lists products added or dropped, award changes, and corrections. If you spot a mistake, <a href="{esc(site['repo_url'])}/issues/new" target="_blank" rel="noopener">tell us on GitHub</a> and we'll fix it and note the change.</p>
    <h2>How we make money</h2>
    <p>Links to Amazon carry our Associates tag. If you buy through one, Amazon pays us a commission at no extra cost to you. That's the only money involved. No brand pays for placement, sends us free products, or reviews a page before it's published.</p>
  </section>"""
    about = f"""
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; About</nav>
  <section class="lead prose">
    <h1>About {esc(site['brand'])}</h1>
    <p class="intro">{esc(site['brand'])} compares smart home gear by the protocol it speaks and the system you run, because "works with Alexa" tells you nothing about whether a switch will join your Z-Wave network or show up in Home Assistant.</p>
    {stat_box(s)}
  </section>
  <section class="prose">
    <h2>Who runs it</h2>
    <p>The site is run by a smart home developer who writes Home Assistant integrations. Most "best smart switch" lists mix protocols together and never say which hub you need, so this one is built the other way around.</p>
    <h2>What makes it different</h2>
    <p>Every review page sticks to one protocol, so the products on it can share a network. The Works with column and filter show which systems each product supports. Every page explains its score, and when a listing has a real problem we name it in an avoid pick instead of quietly leaving it out. The full method is on <a href="how-we-rank.html">How we rank</a>.</p>
    <h2>Independence</h2>
    <p>We earn a commission when you buy through our Amazon links. No manufacturer pays for placement, sends free products, or sees a page before it's published. We're not affiliated with Amazon, the Z-Wave Alliance, the Connectivity Standards Alliance, the Thread Group, Lutron, or any manufacturer.</p>
    <h2>Contact</h2>
    <p>Found an error, or a product we should look at? <a href="{esc(site['repo_url'])}/issues/new" target="_blank" rel="noopener">Open an issue on GitHub</a> or email <a href="mailto:{esc(site['contact_email'])}">{esc(site['contact_email'])}</a>.</p>
  </section>"""
    urls = []
    for slug, title, body, desc in [
            ("how-we-rank", "How We Rank Smart Home Gear", method,
             "Where our Amazon data comes from, the score formula, how awards and avoid picks are chosen, and how Works with is decided."),
            ("about", f"About {site['brand']}", about,
             f"{site['brand']} compares smart home gear by protocol and smart home system, with a published scoring method.")]:
        url = f"{base}/{slug}.html" if base else ""
        (OUT / f"{slug}.html").write_text(
            page(site, f"{title} | {site['brand']}", body, description=desc, canonical=url,
                 updated=nice_date(today)), encoding="utf-8")
        urls.append((url, today))
    return urls


def build_policies(site):
    """privacy.html and terms.html. Their sitemap date is the wording's own date (policy_text.py)."""
    base, brand, email = base_url(site), site["brand"], site["contact_email"]
    urls = []
    for slug, title, when, desc, text in [
            ("privacy", "Privacy policy", policy_text.PRIVACY_UPDATED,
             f"What {brand} collects, how the request form uses your email address, and how to have it deleted.",
             policy_text.privacy(brand, email, "which smart home system you run",
                                 "The affiliate disclosure is at the bottom of every page.")),
            ("terms", "Terms of use", policy_text.TERMS_UPDATED,
             f"The terms for using {brand}: rankings, Amazon prices, affiliate links and liability.",
             policy_text.terms(brand, email, "how-we-rank.html",
                               "Follow the manufacturer's instructions and your local electrical code. Hire a licensed "
                               "electrician if you aren't sure how to install a wired device."))]:
        url = f"{base}/{slug}.html" if base else ""
        date_line = nice_date(when)
        body = f"""
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; {title}</nav>
  <section class="lead prose"><h1>{title}</h1></section>
  <section class="prose">{text}
    <p class="muted">Last updated {date_line}.</p>
  </section>"""
        (OUT / f"{slug}.html").write_text(
            page(site, f"{title} | {brand}", body, description=desc, canonical=url, updated=date_line), encoding="utf-8")
        urls.append((url, when))
    return urls


def build_search(site):
    fam_slug = {fam: slug for fam, _t, slug, _m in family_index(site)}
    """Write assets/search.json (every ranked product, avoid pick, and page) and search.html.
    The header search box loads the index on first focus and filters it in the browser."""
    sys_words = {"apple-home": "Apple Home HomeKit Siri", "google-home": "Google Home Nest",
                 "alexa": "Alexa Echo Amazon", "home-assistant": "Home Assistant HA",
                 "smartthings": "SmartThings Samsung", "hubitat": "Hubitat", "homey": "Homey"}
    entries = []
    for proto in site["protocols"]:
        for sub in proto["subs"]:
            if not sub.get("ready"):
                continue
            cat = load(f"pages/{sub['slug']}.json")
            ranked = rank_products(cat)
            where = sub["title"]
            entries.append({"t": "r", "n": sub["title"], "g": f"{proto['name']} reviews",
                            "k": f"{proto['name']} {cat.get('family_title', '')} {cat['title']}",
                            "u": f"{sub['slug']}.html"})
            for p in ranked:
                award = p["awards"][0]["label"] if p["awards"] else ""
                entries.append({"t": "p", "n": f"{p['brand']} {p['model']}", "g": where,
                                "k": " ".join([p["name"][:160], proto["name"], cat.get("family_title", ""),
                                               *(sys_words.get(s, "") for s in p["systems"])]),
                                "u": f"{sub['slug']}.html#{p['asin']}", "i": p["image"],
                                "pr": round(p["price"], 2), "r": p["rating"], "s": p["score"], "a": award,
                                "f": fam_slug.get(cat.get("family"), ""), "y": " ".join(p["systems"]),
                                "o": req_ok(sub["slug"], p["asin"]), "c": p["reviews_count"]})
            for a in cat["avoid"]:
                entries.append({"t": "a", "n": f"{a['brand']} {a['model']}", "g": where,
                                "k": f"{a['name'][:160]} {proto['name']} avoid",
                                "u": f"{sub['slug']}.html#avoid-{a['asin']}", "i": a["image"],
                                "pr": round(a["price"], 2), "r": a["rating"], "a": "Avoid"})
    for fam, title, slug, members in family_index(site):
        entries.append({"t": "f", "n": title, "g": "Every protocol compared in one table", "k": f"{title} compare", "u": f"{slug}.html"})
    for slug, title in [("how-we-rank", "How we rank"), ("about", "About ThemisReviews"),
                        ("privacy", "Privacy policy"), ("terms", "Terms of use")]:
        entries.append({"t": "s", "n": title, "g": "Site info", "k": "method score methodology trust", "u": f"{slug}.html"})
    for g in SEASONAL.get("gifts", []):
        if g.get("enabled", True):
            entries.append({"t": "s", "n": g.get("label") or g["title"], "g": "Gift guide", "k": "gift gifts christmas holiday present",
                            "u": f"{g['slug']}.html"})
    img_prefix = "https://m.media-amazon.com/images/I/"
    for e in entries:
        # keep only search words the name and page label don't already cover, once each
        seen = set(re.findall(r"[a-z0-9]+", f"{e['n']} {e['g']}".lower()))
        words = []
        for w in re.findall(r"[a-z0-9]+", e.get("k", "").lower()):
            if w not in seen:
                seen.add(w)
                words.append(w)
        e["k"] = " ".join(words)
        if e.get("i", "").startswith(img_prefix):
            e["i"] = e["i"][len(img_prefix):]
    (ASSETS / "search.json").write_text(json.dumps(entries, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (ASSETS / "search.js").write_text(SEARCH_JS.strip() + "\n", encoding="utf-8")
    (ASSETS / "picker.js").write_text(PICKER_JS.strip() + "\n", encoding="utf-8")
    body = """
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; Search</nav>
  <section class="lead">
    <h1 id="sr-h">Search</h1>
    <p class="intro" id="sr-sum">Type a product, brand, model number, or device type in the search box above.</p>
  </section>
  <section><div id="sr-list" class="sr-list"></div></section>"""
    (OUT / "search.html").write_text(
        page(site, f"Search | {site['brand']}", body, description="Search every product and review on the site.",
             noindex=True), encoding="utf-8")
    return len(entries)


def build_sitemap(site, urls):
    base = base_url(site)
    if not base:
        return
    locs = "".join(f"<url><loc>{esc(u)}</loc><lastmod>{esc(d)}</lastmod></url>" for u, d in urls)
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{locs}</urlset>\n',
        encoding="utf-8")
    write_robots(base)


def build_builds(site, today):
    """Build-list pages for the Rube Goldberg YouTube Shorts (data/builds/<slug>.json, written by the
    themis-shorts pipeline). Each video's end card says themisreviews.com/build/<slug>, so the page lives
    at build-<slug>.html (root, where every relative link works) and build/<slug>.html redirects to it.
    build.html lists them all, and build/index.html sends /build/ there."""
    src = sorted((DATA / "builds").glob("*.json"))
    if not src:
        return []
    base = base_url(site)
    (OUT / "build").mkdir(exist_ok=True)

    def redirect(target, title):
        return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>{esc(title)}</title>\n'
                f'<link rel="canonical" href="{esc(f"{base}/{target}" if base else "../" + target)}">\n'
                f'<meta name="robots" content="noindex, follow">\n'
                f'<meta http-equiv="refresh" content="0; url=../{target}">\n'
                f'<script>location.replace("../{target}" + location.search + location.hash);</script>\n'
                f'</head><body><p><a href="../{target}">{esc(title)}</a></p></body></html>\n')

    # Growth freeze (Adam, 2026-12-27): while data/builds-indexed.json exists, only the build pages it lists
    # stay indexable and in the sitemap. A build page added later is still built and linked from its video,
    # but carries noindex and stays out of the sitemap. Delete the file to end the freeze.
    _keep = DATA / "builds-indexed.json"
    indexed = set(json.loads(_keep.read_text(encoding="utf-8"))["slugs"]) if _keep.exists() else None
    urls, cards = [], []
    for f in src:
        b = json.loads(f.read_text(encoding="utf-8"))
        slug, name = b["slug"], f"build-{b['slug']}"
        hidden = indexed is not None and slug not in indexed
        # one row per device: name and job on the left, price and buy button on the right (fits a phone,
        # which is where people arrive from a Short)
        rows = "".join(
            f'<li style="display:flex;align-items:center;gap:12px;padding:12px 14px;margin:0 0 8px;'
            f'background:var(--card);border:1px solid var(--line);border-radius:10px">'
            f'<div style="flex:1;min-width:0"><b>{i}.</b> <a href="{esc(d["review"])}.html" style="color:#6ea8ff;text-decoration:underline;text-underline-offset:2px">{esc(d["label"])}</a>'
            f'<div class="unit">{esc(d["role"])}</div></div>'
            f'<b style="white-space:nowrap">{money(d["price"])}</b>'
            f'<a class="btn btn-sm" href="{esc(amazon_url(site, d["asin"]))}" target="_blank" '
            f'rel="sponsored nofollow noopener">Amazon</a></li>'
            for i, d in enumerate(b["devices"], 1))
        video = (f'<p><a href="{esc(b["video"])}" target="_blank" rel="noopener" style="color:#6ea8ff;text-decoration:underline;text-underline-offset:2px">Watch the video on YouTube</a></p>'
                 if b.get("video") else "")
        body = f"""
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; <a href="build.html">Builds</a> &rsaquo; {esc(b['title'])}</nav>
  <section class="lead prose">
    <h1>{esc(b['title'])}: the build list</h1>
    <p class="intro">{esc(b['hook'])} Everything in the video, in the order it fires. {esc(b['extra'])}</p>
    {video}
  </section>
  <section>
    <ul style="list-style:none;padding:0;margin:0">{rows}</ul>
    <p>Total: <b>{money(b['total'])}</b> at Amazon prices checked {esc(nice_date(b['checked']))}. Each device name links to our ranked review of its category.</p>
  </section>
  <section class="prose">
    <h2>What else you need</h2>
    <ul>{"".join(f"<li>{esc(n[0].upper() + n[1:])}.</li>" for n in b['needs'])}</ul>
    <h2>The {esc(b['platform'])} automations</h2>
    <ol>{"".join(f"<li>{esc(r)}</li>" for r in b['rules'])}</ol>
    {"".join(f"<p>{esc(c)}</p>" for c in b['caveats'])}
    <p>{esc(b.get("timing") or "Real automations take a second or two to fire. The video speeds that up for comedy.")}</p>
  </section>"""
        url = f"{base}/{name}.html" if base else ""
        (OUT / f"{name}.html").write_text(
            page(site, f"{b['title']} build list ({b['platform']}) | {site['brand']}", body,
                 description=f"{b['hook']} Every device, price and {b['platform']} automation from the video.",
                 canonical=url, updated=nice_date(b["checked"]), noindex=hidden), encoding="utf-8")
        (OUT / "build" / f"{slug}.html").write_text(redirect(f"{name}.html", f"{b['title']} build list"), encoding="utf-8")
        if not hidden:
            urls.append((url, b["checked"]))
        cards.append(f'<li><a href="{name}.html" style="color:#6ea8ff;text-decoration:underline;text-underline-offset:2px"><b>{esc(b["title"])}</b></a> ({esc(b["platform"])}, '
                     f'{money(b["total"])}): {esc(b["hook"])}</li>')
    hub = f"""
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; Builds</nav>
  <section class="lead prose">
    <h1>Smart home builds from our videos</h1>
    <p class="intro">Each of our YouTube Shorts is a ridiculous machine made from real smart home gear. These pages list every device, what it cost, and the automations that run it.</p>
  </section>
  <section class="prose"><ul>{"".join(cards)}</ul></section>"""
    (OUT / "build.html").write_text(
        page(site, f"Smart Home Builds | {site['brand']}", hub,
             description="Every device, price and automation from the Themis Reviews YouTube Shorts.",
             canonical=f"{base}/build.html" if base else "", updated=nice_date(today)), encoding="utf-8")
    (OUT / "build" / "index.html").write_text(redirect("build.html", "Smart home builds"), encoding="utf-8")
    return urls + [(f"{base}/build.html", today)]


def write_favicon_ico(png_path, out_path):
    """Root /favicon.ico for clients that ask for it by name (crawlers, feed readers, bookmarks):
    the square PNG icon wrapped in an ICO container, which every current browser reads."""
    png = png_path.read_bytes()
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        return
    w, h = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    ico = (struct.pack("<HHH", 0, 1, 1)
           + struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(png), 22) + png)
    if not out_path.exists() or out_path.read_bytes() != ico:
        out_path.write_bytes(ico)


def main():
    site = load("site.json")
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "styles.css").write_text(CSS.strip() + "\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    if site.get("custom_domain"):
        (OUT / "CNAME").write_text(site["custom_domain"] + "\n", encoding="utf-8")
    write_favicon_ico(ASSETS / "favicon.png", OUT / "favicon.ico")
    # IndexNow ownership key (Bing, Yandex, Seznam, Naver); pinged by .github/workflows/indexnow.yml
    if site.get("indexnow_key"):
        (OUT / f"{site['indexnow_key']}.txt").write_text(site["indexnow_key"], encoding="utf-8")
    record_prices(site)
    # Top up the known Amazon listing dates (they calibrate the review-age weighting) from every capture.
    added = listing_age.update_dates(sorted((ROOT / "research").glob("*.json")) + sorted((ROOT / "research" / "refresh").glob("*.json")))
    if added:
        print(f"Listing dates: {added} new or earlier from captures")
    # The home page and the sitemap's home entry carry the newest capture date on the site, so
    # "Last updated" and <lastmod> move with every price pass (site.json's own date is a floor).
    captures = [load(f"pages/{sub['slug']}.json")["data_captured"]
                for proto in site["protocols"] for sub in proto["subs"] if sub.get("ready")]
    site["updated"] = max([site["updated"], *captures])
    classic_home = build_home(site)
    print(f"Built classic home page (index-classic.html) with {len(site['protocols'])} protocols")
    urls = [(f"{base_url(site)}/", site["updated"])]
    for proto in site["protocols"]:
        for sub in proto["subs"]:
            if sub.get("ready"):
                urls.append(build_category(site, proto, sub))
    n_cat = len(urls) - 1
    sys_urls, sys_agent = system_pages.build_all(sys.modules[__name__], site)
    urls += sys_urls
    print(f"{system_pages.SYSTEM_NAME} pages: {len(sys_urls)} (review pages with {system_pages.MIN_PICKS}+ picks that work with it)")
    print(f"CSV downloads: {n_cat} page files + {ALL_CSV} ({write_all_csv()} rows)")
    fam = build_family_pages(site)
    seas = build_seasonal(site)
    best = build_best_of(site, datetime.date.today().isoformat())
    if best:  # public from best_of.REVEAL_DATE: sitemap + agent index, same as the seasonal pages
        seas.append(best)
    tracker = [(f"{base_url(site)}/{slug}.html", d) for slug, d in build_price_tracker(site)]
    builds = build_builds(site, datetime.date.today().isoformat())
    urls += fam + seas + tracker + build_trust_pages(site) + build_policies(site) + builds
    n_search = build_search(site)
    build_sitemap(site, urls)
    if base_url(site):
        # Agent-readable index of the same public pages the sitemap lists (review pages are
        # listed in detail; product-type and seasonal pages by URL).
        other = ([{"title": u.rsplit("/", 1)[-1].replace(".html", "").replace("-", " ").capitalize(), "url": u}
                  for u, _d in fam + seas]
                 + [{"title": "Price tracker: tracked Amazon prices, biggest drops and rises, dataset download" if u.endswith("price-tracker.html")
                     else f"Price report {u[-12:-5]}", "url": u} for u, _d in tracker]
                 + [{"title": "Price history dataset (CSV)", "url": f"{base_url(site)}/price-history.csv"},
                    {"title": "Every review page's picks, prices, ratings and scores (CSV)",
                     "url": f"{base_url(site)}/{ALL_CSV}"}]
                 + sys_agent)
        write_agent_index(site, other)
        st = agent_extras.build(OUT, site["brand"], base_url(site), site["affiliate_tag"], LINK_NOTE, site["description"],
                                site.get("mcp_endpoint"))
        print(f"Agent files: products.json ({st['products']} products), {st['markdown']} .md twins, llms-full.txt, "
              f"changes.json + feed.xml ({st['changes']} notes), openapi.json; {st['amazon_links']} Amazon links, all tagged")
    print(f"search index: {n_search} entries")
    print(f"{n_cat} category pages + {len(fam)} product-type pages + {len(seas)} seasonal pages -> {OUT}")
    # Last, because it reads the JSON twins, index.json, the price history and the classic home written above.
    react_home.build(site, sys.modules[__name__], classic_home)
    warn_long_names()


SEARCH_JS = r"""
(function(){
  var forms = document.querySelectorAll('.site-search');
  var idx = null, loading = null;
  function load(){
    if (idx) return Promise.resolve(idx);
    if (!loading) loading = fetch('assets/search.json').then(function(r){ return r.json(); })
      .then(function(d){
        d.forEach(function(e){
          var raw = (e.n + ' ' + e.g + ' ' + (e.k || '')).toLowerCase();
          e._h = ' ' + raw.replace(/[^a-z0-9]+/g, ' ') + ' ' + raw.replace(/[^a-z0-9]/g, '');
          e._n = ' ' + e.n.toLowerCase().replace(/[^a-z0-9]+/g, ' ');
        });
        idx = d; return d;
      });
    return loading;
  }
  function tokens(q){ return q.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim().split(' ').filter(Boolean); }
  var TYPE = {r: 3, f: 2.5, s: 1, p: 0, a: -0.5};
  function search(q){
    var ts = tokens(q); if (!ts.length) return [];
    var out = [];
    idx.forEach(function(e){
      var sc = 0;
      for (var i = 0; i < ts.length; i++){
        var tk = ts[i];
        if (e._h.indexOf(tk) < 0) return;
        sc += e._n.indexOf(' ' + tk) >= 0 ? 4 : (e._n.indexOf(tk) >= 0 ? 3 : (e._h.indexOf(' ' + tk) >= 0 ? 1.5 : 1));
      }
      sc += TYPE[e.t] || 0;
      if (e.t !== 'p' && e.t !== 'a') { var all = ts.every(function(tk){ return e._n.indexOf(tk) >= 0; }); if (all) sc += 4; }
      out.push([sc + (e.s || 0) / 1000, e]);
    });
    out.sort(function(a, b){ return b[0] - a[0]; });
    return out.map(function(x){ return x[1]; });
  }
  function esc(s){ return String(s).replace(/[&<>"]/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  function thumb(u){ if (u && u.indexOf('http') !== 0) u = 'https://m.media-amazon.com/images/I/' + u; return u ? u.replace(/\._[^/]*_\.(jpg|png)$/i, '._AC_US80_.$1') : ''; }
  function item(e, full){
    var img = e.i ? '<img src="' + esc(thumb(e.i)) + '" alt=""' + (full ? ' loading="lazy"' : '') + '>' : '<span class="ss-ico">' + (e.t === 'f' ? '&#9638;' : e.t === 'r' ? '&#9733;' : '&#8250;') + '</span>';
    var meta = e.pr != null ? ('$' + e.pr.toFixed(2) + (e.r ? ' &middot; ' + e.r + '&#9733;' : '')) : '';
    var badge = e.a ? '<span class="ss-badge' + (e.t === 'a' ? ' bad' : '') + '">' + esc(e.a) + '</span>' : '';
    return '<a class="ss-item' + (full ? ' full' : '') + '" role="option" href="' + esc(e.u) + '">' + img +
      '<span class="ss-txt"><span class="ss-n">' + esc(e.n) + badge + '</span><span class="ss-g">' + esc(e.g) +
      (meta ? ' &middot; ' + meta : '') + '</span></span></a>';
  }
  forms.forEach(function(form){
    var inp = form.querySelector('input'), panel = form.querySelector('.ss-panel'), sel = -1, timer;
    function close(){ panel.hidden = true; inp.setAttribute('aria-expanded', 'false'); sel = -1; }
    function render(){
      var q = inp.value.trim();
      if (q.length < 2){ close(); return; }
      load().then(function(){
        var res = search(q), pages = res.filter(function(e){ return e.t !== 'p' && e.t !== 'a'; }).slice(0, 3),
            prods = res.filter(function(e){ return e.t === 'p' || e.t === 'a'; }).slice(0, 7);
        var html = pages.concat(prods).map(function(e){ return item(e); }).join('');
        html += res.length ? '<a class="ss-all" href="search.html?q=' + encodeURIComponent(q) + '">' + (res.length === 1 ? 'See 1 result' : 'See all ' + res.length + ' results') + '</a>'
                           : '<div class="ss-none">No matches for "' + esc(q) + '"</div>';
        panel.innerHTML = html; panel.hidden = false; inp.setAttribute('aria-expanded', 'true'); sel = -1;
      });
    }
    inp.addEventListener('focus', load);
    inp.addEventListener('input', function(){ clearTimeout(timer); timer = setTimeout(render, 80); });
    inp.addEventListener('keydown', function(ev){
      var its = panel.querySelectorAll('a');
      if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp'){
        if (panel.hidden || !its.length) return;
        ev.preventDefault();
        sel = (sel + (ev.key === 'ArrowDown' ? 1 : -1) + its.length) % its.length;
        its.forEach(function(a, i){ a.classList.toggle('on', i === sel); });
        its[sel].scrollIntoView({block: 'nearest'});
      } else if (ev.key === 'Enter' && sel >= 0 && its[sel]){ ev.preventDefault(); location.href = its[sel].href; }
      else if (ev.key === 'Escape'){ close(); }
    });
    document.addEventListener('click', function(ev){ if (!form.contains(ev.target)) close(); });
  });
  // full results page
  var list = document.getElementById('sr-list');
  if (list){
    var q = new URLSearchParams(location.search).get('q') || '';
    document.querySelectorAll('.site-search input').forEach(function(i){ i.value = q; });
    if (q.trim()) load().then(function(){
      var res = search(q);
      document.getElementById('sr-h').textContent = 'Results for "' + q + '"';
      document.getElementById('sr-sum').textContent = res.length ? res.length + (res.length === 1 ? ' match.' : ' matches across products and review pages.') : 'No matches. Try a brand, a model number, or a device type like "smart plug".';
      list.innerHTML = res.slice(0, 200).map(function(e){ return item(e, true); }).join('');
    });
  }
})();
"""
SEARCH_VERSION = hashlib.md5(SEARCH_JS.encode("utf-8")).hexdigest()[:8]

PICKER_JS = r"""
(function(){
  var sys = document.getElementById('pk-sys'), fam = document.getElementById('pk-fam'), go = document.getElementById('pk-go');
  var out = document.getElementById('pk-out'), boxes = [].slice.call(document.querySelectorAll('input[name=pk-wo]'));
  if (!go) return;
  var data = null;
  function load(){ return data ? Promise.resolve(data) : fetch('assets/search.json').then(function(r){ return r.json(); }).then(function(d){ data = d; return d; }); }
  function esc(s){ return String(s).replace(/[&<>"]/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  function thumb(u){ if (u && u.indexOf('http') !== 0) u = 'https://m.media-amazon.com/images/I/' + u; return u ? u.replace(/\._[^/]*_\.(jpg|png)$/i, '._AC_US160_.$1') : ''; }
  function wired(){ var o = fam.options[fam.selectedIndex]; return o && o.dataset.wired === '1'; }
  function sync(){
    go.disabled = !fam.value;
    var nb = boxes.filter(function(b){ return b.value === 'neutral'; })[0];
    if (nb){ nb.disabled = !wired(); if (nb.disabled) nb.checked = false; nb.parentNode.classList.toggle('off', nb.disabled); }
  }
  [sys, fam].forEach(function(el){ el.addEventListener('change', function(){ sync(); load(); }); });
  sync();
  function matches(d, s, f, wo){
    var seen = {}, list = [];
    d.forEach(function(e){
      if (e.t !== 'p' || e.f !== f) return;
      if (s && (' ' + e.y + ' ').indexOf(' ' + s + ' ') < 0) return;
      var ok = ' ' + e.o + ' ';
      for (var i = 0; i < wo.length; i++) if (ok.indexOf(' ' + wo[i] + ' ') < 0) return;
      var id = e.u.split('#')[1] || e.n;
      if (seen[id] && seen[id].s >= e.s) return;
      seen[id] = e;
    });
    for (var k in seen) list.push(seen[k]);
    list.sort(function(a, b){ return (b.s - a.s) || (b.c - a.c); });
    return list;
  }
  // top picks: best scores, but one per brand when there's a choice
  function top(list, n){
    var picks = [], brands = {};
    list.forEach(function(e){ var br = e.n.split(' ')[0]; if (picks.length < n && !brands[br]){ brands[br] = 1; picks.push(e); } });
    list.forEach(function(e){ if (picks.length < n && picks.indexOf(e) < 0) picks.push(e); });
    return picks;
  }
  function card(e){
    return '<a class="pk-card" href="' + esc(e.u) + '"><img src="' + esc(thumb(e.i)) + '" alt="">' +
      '<span class="pk-body">' + (e.a ? '<span class="ss-badge">' + esc(e.a) + '</span>' : '') +
      '<b>' + esc(e.n) + '</b><span class="pk-meta">' + esc(e.g) + '</span>' +
      '<span class="pk-meta">$' + e.pr.toFixed(2) + ' &middot; ' + e.r + '&#9733; &middot; score ' + e.s + '</span>' +
      '<span class="pk-link">Read the review &rarr;</span></span></a>';
  }
  go.addEventListener('click', function(){
    var s = sys.value, f = fam.value, wo = boxes.filter(function(b){ return b.checked && !b.disabled; }).map(function(b){ return b.value; });
    var famName = fam.options[fam.selectedIndex].text, sysName = s ? sys.options[sys.selectedIndex].text : '';
    out.innerHTML = '<p class="muted">Finding your picks...</p>';
    load().then(function(d){
      var all = matches(d, '', f, []), hit = matches(d, s, f, wo);
      var params = []; if (s) params.push('system=' + encodeURIComponent(s)); if (wo.length) params.push('without=' + wo.join(','));
      var link = f + '.html' + (params.length ? '?' + params.join('&') : '');
      var what = famName.toLowerCase() + (sysName ? ' that work with ' + sysName : '') +
        (wo.length ? (sysName ? ' and' : ' that') + ' work without ' + wo.map(function(w){ return {neutral: 'a neutral wire', hub: 'a hub', sub: 'a subscription'}[w]; }).join(' or ') : '');
      var html;
      if (!hit.length){
        html = '<p><b>None of the ' + all.length + ' ' + esc(famName.toLowerCase()) + ' we rank match all of that.</b> ' +
          'Try dropping one of the "work without" options' + (s ? ', or pick a different system' : '') + '. Here are the top picks overall:</p>' +
          '<div class="pk-cards">' + top(all, 3).map(card).join('') + '</div>' +
          '<a class="btn ghost" href="' + esc(f) + '.html">Compare all ' + all.length + ' ' + esc(famName.toLowerCase()) + '</a>';
      } else {
        html = '<p><b>' + hit.length + ' of ' + all.length + '</b> ' + esc(what) + (hit.length === 1 ? '. Our pick:</p>' : '. Our top ' + Math.min(3, hit.length) + ':</p>') +
          '<div class="pk-cards">' + top(hit, 3).map(card).join('') + '</div>' +
          '<a class="btn ghost" href="' + esc(link) + '">See all ' + hit.length + ' in one table &rarr;</a>';
        if (!s) html += '<p class="tiny muted pk-tip">Starting fresh? Matter devices work with Apple Home, Google Home, Alexa, SmartThings, and Home Assistant, so you aren\'t locked in.</p>';
      }
      html += '<p class="tiny muted">Ranked by each product\'s score on its own protocol page. <a href="how-we-rank.html">How we rank</a></p>';
      out.innerHTML = html;
      out.scrollIntoView({behavior: 'smooth', block: 'nearest'});
    });
  });
})();
"""
PICKER_VERSION = hashlib.md5(PICKER_JS.encode("utf-8")).hexdigest()[:8]


CSS = r"""
:root{
  --bg:#0b0a17; --card:#15132a; --card-2:#1d1a38; --ink:#efe9dc; --muted:#a7a1bd; --line:#2c2850;
  --gold:#d8b25a; --gold-ink:#f0d48c; --purple:#7a5bc7; --purple-ink:#b9a3f0;
  --pro:#5fc98f; --con:#ff8a7a;
  --shadow:0 1px 2px rgba(0,0,0,.5),0 12px 34px rgba(0,0,0,.55);
  --radius:14px; --max:1060px;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  background-image:radial-gradient(1200px 600px at 80% -10%,rgba(122,91,199,.18),transparent 60%);
  font:16px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
main{max-width:var(--max);margin:0 auto;padding:0 20px 40px}
h1,h2,.logo span{font-family:Cinzel,Georgia,serif;letter-spacing:.01em}
h1{font-size:2.1rem;line-height:1.15;margin:.2em 0}
h2{font-size:1.6rem;margin:2.2rem 0 1rem;color:var(--gold-ink)}
h3{margin:0 0 6px;font-size:1rem}
.muted{color:var(--muted)}
/* header */
header.site{max-width:var(--max);margin:0 auto;padding:16px 20px;display:flex;align-items:center;gap:16px;flex-wrap:wrap}
.logo{display:inline-flex;align-items:center;gap:12px}
.logo img{width:48px;height:48px;border-radius:50%;border:1px solid var(--gold)}
.logo span{font-size:1.4rem;color:var(--gold-ink)}
.slogan{color:var(--muted);font-size:.95rem}
.home-head{padding-top:20px}
.banner{display:block;line-height:0;width:100%;max-width:820px;margin:0 auto}
.banner img{width:100%;height:auto;border-radius:var(--radius);box-shadow:var(--shadow);border:1px solid var(--line)}
.notice{max-width:var(--max);margin:0 auto 8px;padding:8px 20px;color:var(--gold-ink);font-size:.85rem}
/* lead */
.lead{padding:14px 0 8px}
.lead .sub{font-size:1.15rem;color:var(--muted);margin:.3em 0;max-width:75ch}
.group-sub{color:var(--muted);margin:-6px 0 16px}
.section-head{margin-top:2.6rem}
/* jump bar */
.jump{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 0}
.jump a{background:var(--card-2);border:1px solid var(--line);border-radius:20px;
  padding:6px 14px;font-size:.88rem;font-weight:600}
.jump a:hover{border-color:var(--gold);color:var(--gold-ink)}
.jump .jump-all{border-color:var(--purple);color:var(--purple-ink)}
/* comparison table */
.swipe-hint{display:none}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:var(--radius);background:var(--card)}
table{border-collapse:collapse;width:100%;min-width:860px;font-size:.88rem}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{background:rgba(122,91,199,.12);font-size:.76rem;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
td:first-child{white-space:nowrap;font-weight:700}
td:first-child a{color:var(--gold-ink)}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover td{background:rgba(216,178,90,.04)}
/* protocol cards */
section[id]{scroll-margin-top:16px}
.proto{background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);
  border-top:3px solid var(--gold);padding:22px 24px;margin:22px 0}
.proto-head{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}
.proto-head h2{margin:0}
.proto-band{font-size:.8rem;color:var(--purple-ink);border:1px solid var(--line);
  background:var(--card-2);border-radius:20px;padding:2px 10px}
.proto-sum{margin:.6em 0 0;font-size:1.05rem}
.verdict{margin:14px 0 18px;padding:12px 16px;background:var(--card-2);
  border-left:3px solid var(--purple);border-radius:8px;color:var(--ink)}
.verdict b{color:var(--purple-ink)}
.pc{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.pc ul{margin:0;padding-left:20px} .pc li{margin:5px 0}
.pros h3{color:var(--pro)} .cons h3{color:var(--con)}
.pros li::marker{color:var(--pro)} .cons li::marker{color:var(--con)}
/* sub-section dropdown */
details.subs{margin:20px 0 0;border:1px solid var(--line);border-radius:10px;background:var(--card-2)}
details.subs>summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:10px;
  padding:12px 16px;font-weight:700;color:var(--gold-ink)}
details.subs>summary::-webkit-details-marker{display:none}
details.subs>summary::after{content:"";margin-left:auto;width:9px;height:9px;
  border-right:2px solid var(--gold);border-bottom:2px solid var(--gold);transform:rotate(45deg);transition:transform .15s}
details.subs[open]>summary::after{transform:rotate(-135deg)}
details.subs>summary:hover{color:var(--gold)}
details.subs>summary:focus-visible{outline:2px solid var(--gold);outline-offset:2px;border-radius:10px}
.count{font-size:.75rem;background:var(--purple);color:#fff;border-radius:20px;padding:1px 8px}
.sub-grid{list-style:none;margin:0;padding:4px 16px 16px;display:grid;
  grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:8px}
.sub-link{display:flex;align-items:center;justify-content:space-between;gap:8px;
  background:var(--card);border:1px solid var(--line);border-radius:9px;padding:10px 12px;font-size:.92rem}
a.sub-link{color:var(--gold-ink);border-color:rgba(216,178,90,.45)}
a.sub-link:hover{border-color:var(--gold);background:var(--card-2)}
.sub-link.soon{color:var(--muted)}
.soon-tag{flex:none;font-size:.68rem;text-transform:uppercase;letter-spacing:.04em;
  border:1px solid var(--line);border-radius:20px;padding:1px 8px}
/* footer */
footer{max-width:var(--max);margin:0 auto;padding:24px 20px 50px;border-top:1px solid var(--line)}
.disclosure{font-size:.85rem;color:var(--muted);max-width:80ch}
footer .muted{font-size:.85rem}
footer a{color:var(--gold-ink)}
.to-top{display:none}
/* quick navigation */
.quicknav{margin:22px 0 6px;padding:18px 20px;background:var(--card);border:1px solid var(--line);border-left:3px solid var(--gold);border-radius:var(--radius)}
.quicknav h2{margin:0 0 12px;font-size:1.25rem}
.quicknav-controls{display:flex;flex-wrap:wrap;gap:12px;align-items:center}
.quicknav select{appearance:none;-webkit-appearance:none;background-color:var(--card-2);color:var(--ink);border:1px solid var(--line);
  border-radius:9px;padding:10px 40px 10px 14px;font:inherit;font-size:.95rem;min-width:240px;cursor:pointer;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath fill='none' stroke='%23d8b25a' stroke-width='1.6' d='M1 1.5l5 5 5-5'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right 14px center}
.quicknav select:disabled,.quicknav .btn:disabled{opacity:.5;cursor:not-allowed}
.quicknav select:focus-visible,.quicknav .btn:focus-visible{outline:2px solid var(--gold);outline-offset:1px}
.quicknav option:disabled{color:#7d7896}
.quicknav .btn{border:0;cursor:pointer;font:inherit;font-weight:700;padding:10px 22px}
[hidden]{display:none!important}
.qn-modes{display:flex;flex-wrap:wrap;gap:16px;align-items:center;margin:0 0 12px;font-size:.95rem}
.qn-modes-label{color:var(--muted)}
.qn-modes label{display:inline-flex;align-items:center;gap:6px;cursor:pointer}
.qn-modes input{accent-color:var(--gold)}
.h-small{font-size:1.15rem;margin:22px 0 10px}
.chip{display:inline-block;padding:2px 9px;margin:2px 4px 2px 0;border:1px solid var(--line);border-radius:999px;font-size:.8rem;white-space:nowrap;background:var(--card-2)}
.btn.btn-sm{padding:6px 12px;font-size:.85rem;margin:0}
.ptable a.btn,.ptable a.btn:visited{color:#1d1405;text-decoration:none}
.fam-filters{display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin:8px 0 12px}
.fam-filters>label{display:flex;flex-direction:column;gap:4px;font-size:.85rem;color:var(--muted)}
.ms-field{display:flex;flex-direction:column;gap:4px;font-size:.85rem;color:var(--muted);position:relative}
.ms{position:relative}
/* The protocol multi-select (details) and the native selects beside it share one box and chevron. */
.ms summary,.fam-filters select{box-sizing:border-box;height:40px;display:flex;align-items:center;list-style:none;cursor:pointer;
  appearance:none;-webkit-appearance:none;background-color:var(--card-2);color:var(--ink);border:1px solid var(--line);border-radius:10px;
  padding:0 36px 0 12px;min-width:170px;font:inherit;font-size:.95rem;line-height:1.2;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath fill='none' stroke='%23d8b25a' stroke-width='1.6' d='M1 1.5l5 5 5-5'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 14px center}
.fam-filters select{display:block}
.ms summary::-webkit-details-marker{display:none}
.updated{font-size:.85rem;color:var(--muted);margin:2px 0 10px}
.updated time{color:var(--ink)}
.changes{font-size:.85rem;color:var(--muted);margin:-4px 0 12px}
.changes summary{cursor:pointer;color:var(--gold);width:max-content}
.changes ul{margin:6px 0 0;padding-left:18px}
.changes li{margin:3px 0}
.foot-links{margin:6px 0}
.foot-links a{color:var(--gold-ink)}
.prose{max-width:760px}
.prose h2{margin-top:28px}
.prose li{margin:6px 0}
.stat-box{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:18px 0 8px}
.stat-box div{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}
.stat-box b{display:block;font-size:1.5rem;color:var(--gold-ink)}
.stat-box span{font-size:.8rem;color:var(--muted)}
@media (max-width:600px){.stat-box{grid-template-columns:repeat(2,1fr)}}
.site-search{position:relative;margin-left:auto;flex:0 1 320px}
.data-dl{font-size:.8rem;color:var(--muted);margin:0 0 14px}
.data-dl .csv-dl{color:var(--gold);text-decoration:underline;text-underline-offset:2px;white-space:nowrap}
.home-head .site-search{flex:1 1 100%;max-width:640px;margin:14px auto 0}
.site-search input{width:100%;box-sizing:border-box;height:40px;padding:0 12px 0 36px;border-radius:10px;border:1px solid var(--line);
  background:var(--card-2) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'%3E%3Ccircle cx='7' cy='7' r='5' fill='none' stroke='%23a7a1bd' stroke-width='1.6'/%3E%3Cpath d='M11 11l3.5 3.5' stroke='%23a7a1bd' stroke-width='1.6' stroke-linecap='round'/%3E%3C/svg%3E") no-repeat 12px center;
  color:var(--ink);font:inherit;font-size:.95rem}
.site-search input:focus{border-color:var(--gold)}
.ss-panel{position:absolute;z-index:50;top:calc(100% + 6px);left:0;right:0;min-width:300px;max-height:70vh;overflow:auto;
  background:var(--card);border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow);padding:6px}
.ss-item{display:flex;align-items:center;gap:10px;padding:8px;border-radius:8px;color:var(--ink);text-decoration:none}
.ss-item:hover,.ss-item.on{background:var(--card-2)}
.ss-item img,.ss-ico{width:40px;height:40px;flex:none;border-radius:6px;background:#fff;object-fit:contain}
.ss-ico{display:flex;align-items:center;justify-content:center;background:var(--card-2);color:var(--gold);font-size:1.1rem}
.ss-txt{display:flex;flex-direction:column;min-width:0}
.ss-n{font-weight:600;font-size:.92rem;overflow:hidden;text-overflow:ellipsis}
.ss-g{font-size:.78rem;color:var(--muted)}
.ss-badge{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:6px;font-size:.68rem;font-weight:700;background:var(--gold);color:#1d1405;vertical-align:1px}
.ss-badge.bad{background:var(--con)}
.ss-all,.ss-none{display:block;padding:10px 8px 6px;font-size:.88rem;color:var(--gold-ink)}
.ss-none{color:var(--muted)}
.sr-list{display:grid;gap:6px;max-width:760px}
.ss-item.full{background:var(--card);border:1px solid var(--line)}
@media (max-width:720px){.site-search{flex:1 1 100%;margin-left:0}.ss-panel{min-width:0}}
.wo-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:2px 0 12px;font-size:.88rem;color:var(--muted);flex-basis:100%}
.wo-opt{display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border:1px solid var(--line);border-radius:999px;background:var(--card-2);color:var(--ink);cursor:pointer}
.wo-opt:has(input:checked){border-color:var(--gold);background:#2a2440}
.wo-opt input{accent-color:var(--gold);margin:0}
.picker h2{margin-top:0}
.pk-q{margin:12px 0}
.pk-q label,.pk-lbl{display:block;margin-bottom:6px;color:var(--ink);font-weight:600}
.pk-n{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;background:var(--gold);color:#1d1405;font-size:.8rem;margin-right:6px}
.picker select{max-width:420px;width:100%}
.picker .wo-row{margin:0}
.wo-opt.off{opacity:.45;cursor:not-allowed}
.pk-out{margin-top:14px}
.pk-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:10px 0 14px}
.pk-card{display:flex;flex-direction:column;background:var(--card-2);border:1px solid var(--line);border-radius:12px;overflow:hidden;color:var(--ink);text-decoration:none}
.pk-card:hover{border-color:var(--gold)}
.pk-card img{width:100%;height:140px;object-fit:contain;background:#fff}
.pk-body{display:flex;flex-direction:column;gap:3px;padding:10px 12px}
.pk-body .ss-badge{align-self:flex-start;margin:0 0 4px}
.pk-meta{font-size:.82rem;color:var(--muted)}
.pk-link{margin-top:4px;font-size:.85rem;color:var(--gold-ink)}
.pk-tip{margin-top:10px}
@media (max-width:720px){.pk-cards{grid-template-columns:1fr}.pk-card{flex-direction:row}.pk-card img{width:96px;height:auto;min-height:96px}}
.unit{font-size:.8rem;color:var(--muted);margin-top:2px;white-space:nowrap}
.ptable .unit{white-space:normal;font-size:.75rem;line-height:1.25}
.hero-card .unit{margin:-4px 0 8px}
.ms[open] summary{border-color:var(--gold)}
.ms-panel{position:absolute;z-index:30;top:calc(100% + 6px);left:0;min-width:220px;background:var(--card);border:1px solid var(--line);
  border-radius:10px;padding:8px;box-shadow:0 10px 30px rgba(0,0,0,.5)}
.ms-opt{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:8px;color:var(--ink);font-size:.95rem;cursor:pointer}
.ms-opt:hover{background:var(--card-2)}
.ms-opt input{accent-color:var(--gold);width:16px;height:16px;margin:0}
.ms-panel .linkish{display:block;margin:4px 10px 2px}
.linkish{background:none;border:0;color:var(--purple-ink);cursor:pointer;font:inherit;font-size:.85rem;text-decoration:underline}

.proto-diff{margin:16px 0 4px;background:var(--card);border:1px solid var(--line);border-left:3px solid var(--purple);border-radius:var(--radius);padding:12px 16px}
.proto-diff summary{cursor:pointer;font-weight:700;color:var(--gold-ink)}
.proto-diff[open] summary{margin-bottom:8px}
.avoid-note{color:#f08a80;margin-top:2px}
.diff-card{border-top:1px solid var(--line);padding:12px 0}
.diff-card:first-of-type{border-top:0}
.diff-head{margin-bottom:6px}
.fam-all{border-color:var(--gold)}
.table-filter{margin:0 0 6px}
.fit-bar{margin:12px 0;padding:10px 14px;border-radius:10px;background:var(--card);box-shadow:var(--shadow);font-size:.92rem;border-left:4px solid var(--gold)}
.fit-bar[hidden]{display:none}
.fit-clear{margin-left:6px;font:inherit;font-weight:700;background:none;border:0;padding:4px 2px;color:inherit;text-decoration:underline;cursor:pointer}
.nofit{opacity:.45;filter:grayscale(.6)}
.card.nofit .rank::after{content:" · doesn't fit";font-size:.75em;font-weight:600}
.or-divider{text-align:center;margin:20px 0 6px;font-family:Cinzel,Georgia,serif;font-size:2.1rem;font-weight:700;line-height:1.15;letter-spacing:.01em}
@media (max-width:720px){.or-divider{font-size:1.6rem}}
.or-note{text-align:center;color:var(--muted);margin:0 auto 4px;max-width:640px}
.quicknav-bar{margin:4px 0 14px;padding:10px 12px;border-left-width:1px}
.quicknav-bar select{min-width:210px;padding:8px 36px 8px 12px;font-size:.9rem}
.quicknav-bar .btn{padding:8px 18px}
.back-home{display:inline-flex;align-items:center;background:var(--card-2);color:var(--ink);border:1px solid var(--line);
  border-radius:9px;padding:8px 14px;font-size:.9rem;font-weight:600;white-space:nowrap}
.back-home:hover{border-color:var(--gold);color:var(--gold-ink)}
.back-home:focus-visible{outline:2px solid var(--gold);outline-offset:1px}
@media (max-width:720px){
  .quicknav{padding:14px}
  .quicknav-bar{padding:10px}
  .quicknav-bar .quicknav-controls{grid-template-columns:1fr 1fr}
  .quicknav-bar #qn-protocol,.quicknav-bar #qn-review{grid-column:1/-1}
  .quicknav-bar .back-home{order:3;justify-content:center} .quicknav-bar #qn-go{order:4}
  .quicknav-controls{display:grid;grid-template-columns:1fr;gap:8px}
  .quicknav select{min-width:0;width:100%}
}
/* systems */
.sys-icons{display:inline-flex;gap:3px;flex-wrap:nowrap;vertical-align:middle}
.sys-ico{position:relative;display:inline-flex;line-height:0;border-radius:5px;cursor:help;vertical-align:middle}
.sys-ico svg{display:block;border-radius:5px;box-shadow:0 0 0 1px rgba(255,255,255,.12)}
.sys-ico:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.sys-ico::after{content:attr(data-tip);position:absolute;left:50%;bottom:calc(100% + 7px);transform:translateX(-50%);
  background:#0b0a17;color:var(--ink);border:1px solid var(--gold);border-radius:6px;padding:4px 8px;
  font-size:.75rem;font-weight:600;line-height:1.2;white-space:nowrap;pointer-events:none;opacity:0;transition:opacity .12s;z-index:5}
.sys-ico:hover::after,.sys-ico:focus::after{opacity:1}
.ptable th,.ptable td{padding:10px 7px}
.ptable th:first-child,.ptable td:first-child{padding-left:12px}
.ptable td:nth-child(2){white-space:normal;min-width:130px}
.ptable td:nth-child(n+7){min-width:80px}
.ptable th{font-size:.7rem;letter-spacing:.02em}
.legend{margin:8px 0 0}
.sys-table{min-width:980px}
.sys-table td{white-space:normal;font-size:.86rem}
.sys-name{color:var(--gold-ink);font-weight:700;text-decoration:underline;text-decoration-color:rgba(216,178,90,.4);text-underline-offset:3px}
.sys-table .buy{min-width:170px}
.sys-table .buy a:not(.btn){color:var(--gold-ink)}
.btn.small{padding:6px 12px;font-size:.82rem;white-space:nowrap}
.btn.ghost-btn{background:var(--card-2);color:var(--ink);border:1px solid var(--line)}
.btn.ghost-btn:hover{border-color:var(--gold);filter:none}
.sys-table td:first-child{white-space:normal;width:16%;min-width:170px}
.sys-table td:nth-child(2),.sys-table td:nth-child(3){width:26%}
.sys-table td.facts{width:19%;min-width:170px}
.sys-table td.sys-cell{font-weight:400}
.sys-head{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.best-for{margin-top:8px;font-size:.8rem;color:var(--muted)}
.best-for span,.fact span{display:block;font-size:.68rem;text-transform:uppercase;letter-spacing:.04em;color:var(--purple-ink)}
.fact{margin:0 0 6px;font-size:.8rem}
.fact:last-child{margin:0}
.pc-list{margin:0;padding-left:18px} .pc-list li{margin:3px 0}
.pc-list.pros li::marker{color:var(--pro)} .pc-list.cons li::marker{color:var(--con)}
/* category pages */
.tiny{font-size:.8rem} .c{text-align:center}
.crumbs{font-size:.85rem;color:var(--muted);margin:4px 0 0} .crumbs a{color:var(--gold-ink)}
.lead .intro{max-width:75ch;margin:.6em 0}
.stars{--pct:100%;display:inline-block;width:88px;height:16px;vertical-align:-2px;
  background:linear-gradient(90deg,var(--gold) var(--pct),#3a3558 var(--pct));
  -webkit-mask-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='17.6' height='16' viewBox='0 0 20 20'%3E%3Cpath d='M10 1l2.6 5.3 5.9.9-4.3 4.1 1 5.8L10 14.9 4.8 17.6l1-5.8L1.5 7.7l5.9-.9z'/%3E%3C/svg%3E");
  mask-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='17.6' height='16' viewBox='0 0 20 20'%3E%3Cpath d='M10 1l2.6 5.3 5.9.9-4.3 4.1 1 5.8L10 14.9 4.8 17.6l1-5.8L1.5 7.7l5.9-.9z'/%3E%3C/svg%3E");
  -webkit-mask-size:17.6px 16px;mask-size:17.6px 16px;-webkit-mask-repeat:repeat-x;mask-repeat:repeat-x}
.btn{display:inline-block;background:var(--gold);color:#1a1405;font-weight:700;padding:9px 16px;border-radius:9px;font-size:.92rem}
.btn:hover{filter:brightness(1.08)}
.btn.ghost{background:transparent;color:var(--gold-ink);padding:6px 0}
.heroes{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px;margin-top:20px}
.hero-card{display:flex;flex-direction:column;gap:10px;background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);
  padding:22px 18px 18px;border-top:4px solid var(--pro);position:relative;transition:transform .1s}
.hero-card:hover{transform:translateY(-2px)}
.hero-card img{width:100%;height:150px;object-fit:contain;background:#fff;border-radius:10px}
.hero-tag{position:absolute;top:-12px;left:16px;background:var(--pro);color:#08130c;font-size:.72rem;font-weight:800;
  letter-spacing:.04em;text-transform:uppercase;padding:3px 10px;border-radius:20px}
.hero-card.budget{border-top-color:#5b9bff} .hero-card.budget .hero-tag{background:#5b9bff;color:#06101f}
.hero-card.premium{border-top-color:var(--purple)} .hero-card.premium .hero-tag{background:var(--purple);color:#fff}
.hero-card.special{border-top-color:var(--gold)} .hero-card.special .hero-tag{background:var(--gold);color:#1a1405}
.hero-brand{font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.hero-name{font-weight:700}
.hero-why{margin:4px 0 0;font-size:.9rem;color:var(--muted)}
.hero-price{font-size:1.4rem;font-weight:800;margin-top:auto}
.hero-card .btn{text-align:center}
.ptable{min-width:900px}
.ptable td{white-space:nowrap} .ptable td:nth-child(n+7){white-space:normal} .ptable td:first-child{font-weight:400}
.ptable a{color:var(--gold-ink);font-weight:600}
tr.avoid-row td{background:#2a1420;color:#ff9d94;font-weight:600;white-space:normal}
tr.avoid-row a{color:#ff9d94;text-decoration:underline}
.card{background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);padding:22px;margin:18px 0;position:relative;overflow:hidden}
.card.awarded{border:1px solid rgba(216,178,90,.35)}
.rank{position:absolute;top:0;left:0;background:var(--ink);color:var(--bg);font-weight:800;font-size:.95rem;padding:4px 12px;border-bottom-right-radius:12px}
.card.awarded .rank{background:var(--gold)}
.card-head{display:grid;grid-template-columns:132px 1fr auto;gap:18px;align-items:start}
.card-img img{width:132px;height:132px;object-fit:contain;background:#fff;border-radius:10px}
.badges{display:flex;flex-wrap:wrap;gap:6px;min-height:4px}
.badge{display:inline-block;background:var(--pro);color:#08130c;font-size:.68rem;font-weight:800;text-transform:uppercase;letter-spacing:.03em;padding:2px 9px;border-radius:20px}
.badge.budget{background:#5b9bff;color:#06101f} .badge.premium{background:var(--purple);color:#fff} .badge.special{background:var(--gold);color:#1a1405}
.card-title .brand{font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;margin-top:6px}
.card-title h3{margin:.1em 0 .4em;font-size:1.08rem;line-height:1.35}
.rate b{margin:0 4px 0 6px}
.scorebar{position:relative;height:8px;background:var(--line);border-radius:6px;margin:12px 0 0;max-width:280px}
.scorebar span{position:absolute;left:0;top:0;bottom:0;background:linear-gradient(90deg,var(--purple),var(--gold));border-radius:6px}
.scorebar em{position:absolute;right:-2px;top:12px;font-size:.75rem;color:var(--muted);font-style:normal}
.card-buy{text-align:right}
.price{font-size:1.6rem;font-weight:800}
.card-buy .btn{margin:8px 0 6px}
.card .verdict{margin:22px 0 14px}
.specs{display:grid;grid-template-columns:repeat(4,1fr);gap:10px 18px;margin:0 0 16px;padding:14px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.spec dt{font-size:.72rem;color:var(--muted);text-transform:uppercase;letter-spacing:.03em}
.spec dd{margin:2px 0 0;font-weight:600;font-size:.92rem}
.pc h4{margin:0 0 6px} .pros h4{color:var(--pro)} .cons h4{color:var(--con)}
.avoid h2{color:#ff6b5c}
.avoid-lead{max-width:75ch;color:var(--muted)}
.avoid-card{position:relative;background:var(--card);border:2px solid #e0483c;border-radius:var(--radius);padding:22px;margin:18px 0;box-shadow:var(--shadow)}
.avoid-flag{position:absolute;top:-13px;left:18px;background:#c0261e;color:#fff;font-weight:800;font-size:.78rem;letter-spacing:.05em;text-transform:uppercase;padding:4px 14px;border-radius:20px}
.avoid-head{display:grid;grid-template-columns:110px 1fr;gap:16px;align-items:center}
.avoid-card .card-img img{width:110px;height:110px}
.avoid-card .verdict{background:none;border:0;padding:0;color:#ff9d94}
.reasons h4{margin:0 0 6px;color:#ff6b5c} .reasons ul{margin:0 0 16px;padding-left:20px} .reasons li{margin:6px 0}
.guide details{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:8px 0}
.guide summary{font-weight:700;cursor:pointer}
.pick-family{font-size:1.2rem;margin:30px 0 10px;color:var(--gold-ink)}
.works{margin-top:6px;font-size:.85rem;color:var(--muted);display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.pick-more{color:var(--purple-ink)}
.seasonal-strip{margin-top:26px}
.guide details p{margin:.6em 0 0;color:var(--muted)}
.sub-grid.flat{padding:0}
@media (max-width:720px){
  .heroes{grid-template-columns:1fr}
  .card{padding:16px}
  .card-head{grid-template-columns:96px 1fr;gap:12px}
  .card-img img{width:96px;height:96px}
  .card-buy{grid-column:1/-1;display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px 12px;text-align:left}
  .card-buy .price{font-size:1.45rem}
  .card-buy .btn{grid-row:2;grid-column:1/-1;text-align:center;padding:13px 16px;margin:0}
  .specs{grid-template-columns:repeat(2,1fr)}
  .ptable td:nth-child(2),.ptable th:nth-child(2){position:sticky;left:0;z-index:1;background:var(--card);white-space:normal;min-width:120px}
  .ptable th:nth-child(2){background:#1e1a3a}
  #compare .ptable tr>:first-child{position:static;box-shadow:none}
}
@media (max-width:720px){
  header.site{padding:10px 16px}
  .home-head{padding-top:12px}
  .slogan{display:none}
  main{padding:0 16px 32px}
  h1{font-size:1.6rem}
  h2{font-size:1.3rem;margin:1.8rem 0 .8rem}
  .lead .sub{font-size:1rem}
  .jump{flex-wrap:nowrap;overflow-x:auto;position:sticky;top:0;z-index:20;margin:12px -16px 0;
    padding:8px 16px;background:rgba(11,10,23,.94);backdrop-filter:blur(6px);
    border-bottom:1px solid var(--line);scrollbar-width:none}
  .jump::-webkit-scrollbar{display:none}
  .jump a{flex:none}
  section[id]{scroll-margin-top:60px}
  .swipe-hint{display:block;margin:-4px 0 8px;font-size:.8rem;color:var(--muted)}
  #compare tr>:first-child{position:sticky;left:0;z-index:1;background:var(--card);
    box-shadow:6px 0 8px -6px rgba(0,0,0,.9)}
  #compare th:first-child{background:#1e1a3a}
  .proto{padding:18px 16px}
  .pc{grid-template-columns:1fr}
  .sub-grid{grid-template-columns:1fr;padding:4px 12px 12px}
  .to-top{display:flex;align-items:center;justify-content:center;position:fixed;right:16px;bottom:18px;z-index:30;
    width:44px;height:44px;border-radius:50%;background:var(--gold);color:#1a1405;font-weight:800;font-size:1.2rem;
    box-shadow:0 4px 14px rgba(0,0,0,.6);opacity:0;pointer-events:none;transition:opacity .2s}
  .to-top.show{opacity:1;pointer-events:auto}
}
/* holiday-themed strip buttons (see HOLIDAY_THEMES in build.py) */
.seasonal-strip a.hol{position:relative;font-weight:800;color:#fff;border:2px solid #fff;
  text-shadow:0 1px 2px rgba(0,0,0,.55);transition:transform .15s,filter .15s}
.seasonal-strip a.hol:hover{filter:brightness(1.15);transform:translateY(-1px)}
.seasonal-strip a.hol:focus-visible{outline:3px solid #fff;outline-offset:2px}
.seasonal-strip a.hol::before{margin-right:.45em;text-shadow:none}
.seasonal-strip a.hol.hol-patriotic{border-color:#fff;box-shadow:0 0 0 2px #b22234;padding-bottom:18px;
  background:repeating-linear-gradient(180deg,#b22234 0 3px,#fff 3px 6px) left bottom/100% 9px no-repeat,
    radial-gradient(circle,rgba(255,255,255,.3) 1px,transparent 1.6px) 0 0/12px 12px,#0a3161}
.seasonal-strip a.hol.hol-patriotic::before{content:"\2605\2605\2605";color:#fff;letter-spacing:1px}
.seasonal-strip a.hol.hol-christmas{border-color:#c8102e;padding-bottom:16px;
  background:repeating-linear-gradient(135deg,#c8102e 0 6px,#fff 6px 12px) left bottom/100% 7px no-repeat,#0b5d2a}
.seasonal-strip a.hol.hol-christmas::before{content:"\2744"}
.seasonal-strip a.hol.hol-new-year{color:#f5d76e;border-color:#d4af37;
  background:radial-gradient(circle,rgba(245,215,110,.75) 1px,transparent 1.6px) 0 0/14px 14px,
    linear-gradient(135deg,#0b0b1e,#2a1f5c)}
.seasonal-strip a.hol.hol-new-year::before{content:"\2726";color:#f5d76e}
.seasonal-strip a.hol.hol-black-friday{color:#ffd400;border-color:#ffd400;background:#000}
.seasonal-strip a.hol.hol-black-friday::before{content:"%";font-weight:900}
.seasonal-strip a.hol.hol-cyber-monday{color:#00e5ff;border-color:#ff00c8;
  box-shadow:0 0 10px rgba(0,229,255,.45);background:linear-gradient(135deg,#0f0c29,#302b63)}
.seasonal-strip a.hol.hol-cyber-monday::before{content:"\00BB"}
.seasonal-strip a.hol.hol-prime-day{border-color:#ffb400;background:linear-gradient(135deg,#0b3d91,#00a8e1)}
.seasonal-strip a.hol.hol-prime-day::before{content:"\2713";color:#ffb400}
.seasonal-strip a.hol.hol-thanksgiving{color:#ffe8c2;border-color:#e8a33d;background:linear-gradient(135deg,#7a3e12,#c2601d)}
.seasonal-strip a.hol.hol-thanksgiving::before{content:"\2766"}
.seasonal-strip a.hol.hol-halloween{color:#ff8c1a;border-color:#ff8c1a;padding-bottom:16px;
  background:repeating-linear-gradient(135deg,#ff8c1a 0 6px,#111 6px 12px) left bottom/100% 6px no-repeat,#1a1023}
.seasonal-strip a.hol.hol-halloween::before{content:"\263E"}
.seasonal-strip a.hol.hol-valentines{border-color:#ffccd5;background:linear-gradient(135deg,#c9184a,#ff4d6d)}
.seasonal-strip a.hol.hol-valentines::before{content:"\2665"}
.seasonal-strip a.hol.hol-st-patricks{border-color:#f5c542;background:#0b6e3a}
.seasonal-strip a.hol.hol-st-patricks::before{content:"\2618";color:#f5c542}
.seasonal-strip a.hol.hol-easter{color:#3b2a5a;text-shadow:none;border-color:#b39ddb;
  background:linear-gradient(135deg,#ffd6e8,#cde7ff,#e2f7d0)}
.seasonal-strip a.hol.hol-easter::before{content:"\273F"}
.seasonal-strip a.hol.hol-mothers-day{color:#4a1942;text-shadow:none;border-color:#ec407a;
  background:linear-gradient(135deg,#f8bbd0,#e1bee7)}
.seasonal-strip a.hol.hol-mothers-day::before{content:"\273F";color:#ec407a}
.seasonal-strip a.hol.hol-fathers-day{color:#f2d0a4;border-color:#c08a52;background:linear-gradient(135deg,#1b2a41,#324a5f)}
.seasonal-strip a.hol.hol-fathers-day::before{content:"\2605"}
.seasonal-strip a.hol.hol-back-to-school{color:#1d1d1d;text-shadow:none;border-color:#1d1d1d;background:#f2c200}
.seasonal-strip a.hol.hol-back-to-school::before{content:"\270E"}
.seasonal-strip a.hol.hol-festive{border-color:#f1c40f;background:linear-gradient(135deg,#7b1e3a,#c0392b)}
.seasonal-strip a.hol.hol-festive::before{content:"\2726";color:#f1c40f}
/* holiday logo theme (see hol_head in build.py) */
header.hol-head .logo{position:relative;overflow:hidden;background:var(--hol-bg);border:2px solid var(--hol-bd);
  box-shadow:0 0 0 2px var(--hol-ring);border-radius:12px;padding:6px 14px 13px}
header.hol-head .logo::after{content:"";position:absolute;left:0;right:0;bottom:0;height:7px;background:var(--hol-band)}
header.hol-head .logo span{color:var(--hol-ink)}
header.hol-head .banner{position:relative;border-radius:var(--radius);box-shadow:0 0 0 3px var(--hol-bd),0 0 0 6px var(--hol-ring)}
header.hol-head .banner img{border:0;display:block}
header.hol-head .banner::after{content:"";display:block;height:10px;background:var(--hol-band);border-radius:0 0 var(--radius) var(--radius)}
.hol-note{flex:1 1 100%;order:10;margin:4px 0 0;text-align:center;font-weight:700;font-size:1rem;
  color:var(--hol-note);line-height:1.4}
.hol-note::before,.hol-note::after{content:"\2605";margin:0 .5em;color:var(--hol-ring)}
.hol-note{text-align:left;padding-left:4px}
.home-head .hol-note{order:1;margin-top:16px;text-align:center}
.home-head .site-search{order:2}
"""

QUICK_ANSWER_CSS = """
/* quick answer block at the top of each ranking page */
.quick-answer{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--gold);border-radius:var(--radius);padding:14px 18px;margin:14px 0 18px}
.quick-answer h2{margin:0 0 6px;font-size:1.1rem}
.quick-answer p{margin:0 0 8px;max-width:75ch}
.quick-answer ul{margin:0;padding-left:18px} .quick-answer li{margin:4px 0;max-width:80ch}
.quick-answer a{color:var(--gold-ink)}
.system-link{margin:-6px 0 18px;font-size:.95rem} .system-link a{color:var(--gold-ink);font-weight:600}
"""
A11Y_CSS = """
/* accessibility: links in running text are underlined, not marked by color alone */
main p a:not([class]),main li a:not([class]),.crumbs a,footer p a:not(.btn){text-decoration:underline;text-underline-offset:2px}
.skip{position:absolute;left:-9999px;top:8px;z-index:100;background:var(--gold);color:#14100a;padding:10px 14px;border-radius:10px;font-weight:700}
.skip:focus{left:8px}
a:focus-visible,button:focus-visible,select:focus-visible,summary:focus-visible,input:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
"""
# Cinzel is served from our own domain (docs/assets/fonts), so no visitor data goes to Google Fonts.
FONT_CSS = (ASSETS / "fonts" / "fonts.css").read_text(encoding="utf-8").replace("url(", "url(fonts/")
CSS = CSS + price_tracker.CSS + hol_logo_css() + request_form.css("var(--gold)") + QUICK_ANSWER_CSS + A11Y_CSS + best_of.CSS + FONT_CSS
CSS_VERSION = hashlib.md5(CSS.encode('utf-8')).hexdigest()[:8]

if __name__ == "__main__":
    main()
