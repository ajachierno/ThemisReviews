"""System pages: "The N Best <products> for Home Assistant".

One page per review page whose ranking has at least MIN_PICKS products that work with Home
Assistant. Each lists only those picks, in the review page's own order and with the same data,
plus a section on how that protocol connects to Home Assistant and what hardware it needs. The
review page links to it with one line under its quick answer. The home page is not touched.

build.py calls collect() from build_category (it returns the link line for the review page) and
build_all() once every review page is built (it writes the pages and returns sitemap rows).
"""
import copy
import re

SYSTEM = "home-assistant"
SYSTEM_NAME = "Home Assistant"
SUFFIX = "home-assistant"
MIN_PICKS = 5

# How each protocol reaches Home Assistant. General integration facts, not per-product claims;
# the per-product "works with" data comes from the review page.
CONNECT = {
    "zigbee": ("Zigbee devices pair with Home Assistant's Zigbee integration (ZHA) or with Zigbee2MQTT, "
               "through a Zigbee coordinator: a USB stick or network coordinator on the Home Assistant machine. "
               "The brand's own hub and app aren't needed for that. A few brands' devices have quirks, so check "
               "the Zigbee2MQTT supported-devices list or the ZHA device notes for an exact model before buying.",
               [("zigbee-coordinators", "Zigbee coordinators")]),
    "z-wave": ("Z-Wave devices pair with Home Assistant's Z-Wave integration (Z-Wave JS) through a Z-Wave USB "
               "stick or controller. Everything runs locally, with no brand hub or cloud account.",
               [("z-wave-controllers", "Z-Wave controllers")]),
    "matter": ("Matter devices join Home Assistant through its Matter integration. Matter over Wi-Fi only needs "
               "your network; Matter over Thread also needs a Thread border router. Control is local once paired.",
               [("thread-border-routers", "Thread border routers"), ("matter-controllers", "Matter controllers")]),
    "thread": ("Thread devices reach Home Assistant through its Matter (or HomeKit Device) integration and need a "
               "Thread border router on your network.",
               [("thread-border-routers", "Thread border routers")]),
    "wifi": ("Wi-Fi devices connect through the brand's Home Assistant integration. Some of those talk to the "
             "device directly on your network and some go through the brand's cloud, so check which before you "
             "buy if local control matters to you.",
             []),
    "bluetooth": ("Bluetooth devices connect through Home Assistant's Bluetooth support: an adapter on the Home "
                  "Assistant machine, or an ESPHome Bluetooth proxy closer to the device for range. Some also "
                  "need the brand's own integration.",
                  [("bluetooth-proxies", "Bluetooth proxies")]),
    "lutron-clear-connect": ("Caseta devices reach Home Assistant through the Lutron Caseta integration and a "
                             "Lutron Smart Bridge. Control runs locally over your network.",
                             [("lutron-bridges", "Lutron bridges")]),
    "433-mhz-rf": ("433 MHz RF devices need an RF bridge (for example one running Tasmota or ESPHome, or an "
                   "RTL-SDR receiver with rtl_433) to reach Home Assistant.",
                   [("rf-bridges", "RF bridges")]),
}

PAGES = []  # filled by collect(), written by build_all()


def _frozen_slugs():
    """Growth freeze (2026-12-27): while data/system-pages-frozen.json exists, only the review
    pages it lists get a Home Assistant page. Returns None when the file is gone (no freeze)."""
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "system-pages-frozen.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return set(json.load(f).get("slugs", []))


def slug_for(sub_slug):
    return f"{sub_slug}-{SUFFIX}"


def title_for(cat_title, n):
    phrase = re.sub(r"^The (\d+ )?Best ", "", cat_title)
    tail = f" That Work with {SYSTEM_NAME}" if " for " in phrase else f" for {SYSTEM_NAME}"
    return f"The {n} Best {phrase}{tail}"


def collect(b, site, proto, sub, cat, ranked):
    """Record this review page's Home Assistant slice if it qualifies; return the link line for the
    review page (empty string when no page is built)."""
    if SYSTEM_NAME.lower() in cat["title"].lower():
        return ""  # the review page is already about Home Assistant
    fit = [p for p in ranked if SYSTEM in p.get("systems", [])]
    if len(fit) < MIN_PICKS:
        return ""
    frozen = _frozen_slugs()
    if frozen is not None and sub["slug"] not in frozen:
        return ""  # growth freeze: no new Home Assistant pages
    picks = []
    for i, p in enumerate(fit, 1):
        q = copy.copy(p)
        q["full_rank"], q["rank"], q["awards"] = p["rank"], i, []
        picks.append(q)
    noun = re.sub(r"^The (\d+ )?Best ", "", cat["title"])
    PAGES.append({"proto": proto, "sub": sub, "cat": cat, "picks": picks, "total": len(ranked), "noun": noun})
    return (f'\n  <p class="vs-link system-link">Using {SYSTEM_NAME}? '
            f'<a href="{slug_for(sub["slug"])}.html">See the {len(picks)} {b.esc(noun.lower())} that work with it &rarr;</a></p>')


def _quick(b, site, picks, date):
    top = picks[0]
    cheap = min(picks, key=lambda p: p["price"])
    rows = [("Top pick for " + SYSTEM_NAME, top)]
    if cheap["asin"] != top["asin"]:
        rows.append(("Lowest price", cheap))
    items = "".join(
        f'<li><b>{b.esc(label)}:</b> <a href="{b.amazon_url(site, p["asin"])}" target="_blank" rel="sponsored nofollow noopener">'
        f'{b.esc(p["brand"])} {b.esc(p["model"])}</a>, {b.money(p["price"])}, {p["rating"]} stars '
        f'({p["reviews_count"]:,} reviews). {b.esc(p.get("verdict") or "")}</li>' for label, p in rows)
    lead = (f"Our top pick that works with {SYSTEM_NAME} is the {top['brand']} {top['model']} at {b.money(top['price'])}, "
            f"rated {top['rating']} stars from {top['reviews_count']:,} Amazon reviews (prices checked {b.nice_date(date)}).")
    return f"""
  <section class="quick-answer" id="quick-answer" aria-label="Quick answer">
    <h2>Quick answer</h2>
    <p>{b.esc(lead)}</p>
    <ul>{items}</ul>
  </section>"""


def _connect(b, proto_slug, self_slug):
    text, links = CONNECT.get(proto_slug, ("", []))
    if not text:
        return ""
    more = [f'<a href="{s}.html">{b.esc(label)}</a>' for s, label in links if s != self_slug]
    extra = f'<p>What you may need: {" and ".join(more)}, ranked the same way.</p>' if more else ""
    return f"""
  <section class="guide" id="connect">
    <h2>How these connect to {SYSTEM_NAME}</h2>
    <p>{b.esc(text)}</p>{extra}
  </section>"""


def _table(b, site, picks, sub_slug):
    rows = []
    for p in picks:
        note = p.get("systems_label") or ""
        r = b.REQ.get(sub_slug, {}).get(p["asin"]) or {}
        hub = {True: "Yes", False: "No"}.get(r.get("hub"), "")
        rows.append(f'<tr><td class="c">{p["rank"]}</td><td><a href="#{b.esc(p["asin"])}">{b.esc(p["brand"])} {b.esc(p["model"])}</a></td>'
                    f'<td>{b.money(p["price"])}</td><td>{p["rating"]} ({p["reviews_count"]:,})</td>'
                    f'<td class="c">#{p["full_rank"]}</td><td class="c">{hub}</td><td>{b.esc(note)}</td></tr>')
    return ('<div class="tablewrap"><table><tr><th>#</th><th>Product</th><th>Price</th><th>Rating (reviews)</th>'
            '<th>Rank on full list</th><th>Hub needed</th><th>App / hub</th></tr>' + "".join(rows) + "</table></div>"
            '<p class="tiny muted">Hub needed: for Zigbee, Z-Wave, Thread and RF products, the coordinator, controller, border '
            'router or bridge in the next section is that hub; for Wi-Fi and Bluetooth products it means the brand\'s own hub. '
            'Blank means we haven\'t confirmed it.</p>')


def build_all(b, site):
    """Write every collected page. Returns (sitemap rows [(url, lastmod)], agent rows [{title, url}])."""
    base = b.base_url(site)
    urls, agent = [], []
    for e in PAGES:
        proto, sub, cat, picks = e["proto"], e["sub"], e["cat"], e["picks"]
        slug = slug_for(sub["slug"])
        url = f"{base}/{slug}.html" if base else ""
        review = f"{sub['slug']}.html"
        date = cat["data_captured"]
        title = title_for(cat["title"], len(picks))
        cards = "".join(b.render_card(p, site, cat["spec_fields"]) for p in picks)
        body = f"""
  {b.render_quicknav(site["protocols"], compact=True, current=(proto["slug"], sub["slug"]))}
  <nav class="crumbs"><a href="./">Home</a> &rsaquo; <a href="./#{b.esc(proto['slug'])}">{b.esc(proto['name'])}</a> &rsaquo; <a href="{review}">{b.esc(sub['title'])}</a> &rsaquo; {SYSTEM_NAME}</nav>
  <section class="lead">
    <h1>{b.esc(title)}</h1>
    <p class="sub">{len(picks)} of the {e['total']} {b.esc(e['noun'].lower())} on our <a href="{review}">full ranking</a> work with {SYSTEM_NAME}. Same scores, same order, only the ones that fit.</p>
    {b.render_updated(cat.get('updated', date), date, cat.get('changes'))}
  </section>
  {_quick(b, site, picks, date)}
  <section id="compare">
    <h2>At a glance</h2>
    {_table(b, site, picks, sub["slug"])}
  </section>
  {_connect(b, proto["slug"], sub["slug"])}
  <section id="ranked">
    <h2>The ranking</h2>
    <p class="group-sub">Scored out of 100 on the review page's weights. <a href="how-we-rank.html">How we rank</a>. The full list, including products that don't work with {SYSTEM_NAME} and the one to avoid, is on <a href="{review}">{b.esc(cat['title'])}</a>.</p>
    {cards}
  </section>"""
        items = {"@context": "https://schema.org", "@type": "ItemList", "@id": f"{url}#ranking", "name": title,
                 "numberOfItems": len(picks),
                 "itemListElement": [{"@type": "ListItem", "position": p["rank"], "name": p["name"],
                                      "url": b.amazon_url(site, p["asin"]), "item": b.product_ld(p, site)} for p in picks]}
        crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": site["brand"], "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": cat["title"], "item": f"{base}/{review}"},
            {"@type": "ListItem", "position": 3, "name": title, "item": url}]}
        page_title = f"{title} ({date[:4]}) | {site['brand']}"
        webpage = b.webpage_ld(site, url, page_title, cat, items["@id"]) if url else None
        desc = (f"{len(picks)} {e['noun'].lower()} that work with {SYSTEM_NAME}, ranked from real Amazon ratings, "
                f"review counts and prices. Top pick: {picks[0]['brand']} {picks[0]['model']}.")
        (b.OUT / f"{slug}.html").write_text(
            b.page(site, page_title, body, description=desc, canonical=url,
                   structured_data=b.jsonld(items, crumbs, webpage), updated=b.nice_date(cat.get("updated", date)),
                   image=picks[0]["image"]),
            encoding="utf-8")
        if url:
            urls.append((url, date))
            agent.append({"title": title, "url": url})
    return urls, agent
