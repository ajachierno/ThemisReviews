"""Reads the text sections of the classic home page (docs/index-classic.html) for the React home page.

Plain-Python port of home/extract_home.js, so the site build needs no browser. It returns the fields
home/src/home.ts reads (systems, the protocol comparison table, protocol sections, footer) in the same
shape and with the same text the browser's innerText gives, including the capitals that CSS
text-transform adds to table headers and the system table's labels.
"""
import re
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SKIP = {"script", "style", "template", "noscript"}
BLOCK = {"address", "article", "aside", "blockquote", "br", "dd", "details", "dialog", "div", "dl", "dt",
         "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header",
         "hr", "li", "main", "nav", "ol", "p", "section", "summary", "table", "tbody", "td", "tfoot", "th",
         "thead", "tr", "ul", "option", "select"}
WS = re.compile(r"\s+")


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.children, self.parent = tag, dict(attrs), [], parent

    @property
    def classes(self):
        return (self.attrs.get("class") or "").split()

    def walk(self):
        for c in self.children:
            if isinstance(c, Node):
                yield c
                yield from c.walk()

    def find_all(self, pred):
        return [n for n in self.walk() if pred(n)]

    def find(self, pred):
        return next((n for n in self.walk() if pred(n)), None)

    def elements(self):
        return [c for c in self.children if isinstance(c, Node)]

    def next_element(self):
        sib = self.parent.elements() if self.parent else []
        i = sib.index(self)
        return sib[i + 1] if i + 1 < len(sib) else None

    def upper(self):
        """CSS text-transform: uppercase on the classic page (th, and the labels in .best-for / .fact)."""
        if self.tag == "th":
            return True
        p = self.parent
        return self.tag == "span" and p is not None and ({"best-for", "fact"} & set(p.classes)) != set()


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.cur = self.root
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if self.skip:
            if tag in SKIP:
                self.skip += 1
            return
        if tag in SKIP:
            self.skip = 1
            return
        n = Node(tag, attrs, self.cur)
        self.cur.children.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        if not self.skip and tag not in SKIP:
            self.cur.children.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        if self.skip:
            if tag in SKIP:
                self.skip -= 1
            return
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        if not self.skip:
            self.cur.children.append(data)


def _text(n, upper=False):
    if isinstance(n, str):
        return n.upper() if upper else n
    if n.attrs.get("hidden") is not None or n.attrs.get("aria-hidden") == "true" and not n.children:
        return " "
    up = upper or n.upper()
    inner = "".join(_text(c, up) for c in n.children)
    # the .best-for / .fact label spans are display:block on the classic page as well as upper case
    return f" {inner} " if n.tag in BLOCK or (n.tag == "span" and n.upper()) else inner


def txt(n):
    return WS.sub(" ", _text(n)).strip() if n is not None else None


def raw_text(n):
    """textContent (no CSS capitals), for the protocol sections' ranking links."""
    def go(x):
        return x if isinstance(x, str) else "".join(go(c) for c in x.children)
    return WS.sub(" ", go(n)).strip()


def by_id(root, i):
    return root.find(lambda n: n.attrs.get("id") == i)


def extract(html):
    t = Tree()
    t.feed(html)
    doc = t.root
    out = {}
    sysx = by_id(doc, "systems")
    out["systems_intro"] = [txt(p) for p in sysx.find_all(lambda n: n.tag == "p")][:3] if sysx else []
    systems = []
    if sysx:
        tbody = [n for n in sysx.walk() if n.tag == "tbody"]
        for tb in tbody:
            for tr in tb.find_all(lambda n: n.tag == "tr"):
                tds = [n for n in tr.elements() if n.tag in ("td", "th")]
                a = tr.find(lambda n: n.tag == "a")
                lists = [[txt(li) for li in u.find_all(lambda n: n.tag == "li")] for u in tr.find_all(lambda n: n.tag == "ul")]
                buy_cell = tds[4] if len(tds) > 4 else None
                systems.append({
                    "name": txt(a) or (txt(tds[0]) if tds else None), "href": a.attrs.get("href") if a else None,
                    "first": txt(tds[0]) if tds else None, "lists": lists, "cells": [txt(x) for x in tds],
                    "buy": [{"text": txt(x), "href": x.attrs.get("href")} for x in buy_cell.find_all(lambda n: n.tag == "a")] if buy_cell else [],
                })
    out["systems"] = systems
    cmp_ = by_id(doc, "compare")
    if cmp_:
        thead = cmp_.find(lambda n: n.tag == "thead")
        out["glance_head"] = [txt(x) for x in thead.find_all(lambda n: n.tag == "th")] if thead else []
        tb = cmp_.find(lambda n: n.tag == "tbody")
        out["glance"] = [[txt(c) for c in tr.elements() if c.tag in ("td", "th")] for tr in tb.find_all(lambda n: n.tag == "tr")] if tb else []
    else:
        out["glance_head"], out["glance"] = [], []
    protos = []
    for pid in ["z-wave", "zigbee", "wifi", "bluetooth", "thread", "matter", "lutron-clear-connect", "433-mhz-rf"]:
        el = by_id(doc, pid)
        if el is None:
            protos.append(None)
            continue
        h2 = el.find(lambda n: n.tag == "h2")
        badge = None
        if h2 is not None:
            badge = h2.next_element()
        badge = badge or el.find(lambda n: {"freq", "badge"} & set(n.classes))
        h3s = el.find_all(lambda n: n.tag == "h3")
        take = next((n for n in el.walk() if (txt(n) or "").startswith("Our take:") and len(n.elements()) <= 2), None)
        det = el.find(lambda n: n.tag == "details")

        def items(h):
            nx = h.next_element() if h is not None else None
            return [txt(li) for li in nx.find_all(lambda n: n.tag == "li")] if nx is not None else []
        protos.append({
            "id": pid, "name": txt(h2), "badge": txt(badge),
            "summary": next((txt(p) for p in el.find_all(lambda n: n.tag == "p") if not (txt(p) or "").startswith("Our take")), None),
            "take": txt(take),
            "pros": items(h3s[0]) if h3s else [],
            "cons": items(h3s[1]) if len(h3s) > 1 else [],
            "reviews": [{"text": raw_text(a), "href": a.attrs.get("href")} for a in det.find_all(lambda n: n.tag == "a")] if det else [],
        })
    out["protocols"] = protos
    foot = doc.find(lambda n: n.tag == "footer")
    out["footer"] = txt(foot) or ""
    out["footer_links"] = [{"text": txt(a), "href": a.attrs.get("href")} for a in foot.find_all(lambda n: n.tag == "a")] if foot else []
    out["missing"] = [txt(h.parent) for h in doc.find_all(lambda n: n.tag == "h2") if "Missing a protocol" in raw_text(h)]
    return out
