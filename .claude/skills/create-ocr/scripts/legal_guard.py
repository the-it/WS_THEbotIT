#!/usr/bin/env python3
"""Authoritative copyright guard for the selected pages.

Usage: legal_guard.py <batch>

Queries prop=categories through the API (catches template-added categories a
text search misses) for every title in <batch>/selected.json. A page in a
Wikisource:Gemeinfreiheit category is kept only when its target block is provably free
(the category then stems from another block): a numeric TODESJAHR <= current year - 71, or,
with TODESJAHR unset/OFF, a {{REAutor}} whose every name resolves through the author registry
(service.ws_re.register.authors) to authors with a known death year <= current year - 71.
{{REAutor|OFF}} means no author, so no copyright applies and the page is kept.
An unknown author or missing death year drops the page.
Drops are removed from selected.json and recorded in skipped.json. Exit 1 if any.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

from common import (FREE_DEATH_YEAR, USER_AGENT, WIKISOURCE_API, add_skips, load_json,
                    save_json, target_info)


def categories(titles):
    cats = {}
    for i in range(0, len(titles), 50):
        body = {"action": "query", "prop": "categories", "cllimit": "max", "format": "json",
                "formatversion": "2", "titles": "|".join(titles[i:i + 50])}
        while True:
            req = urllib.request.Request(WIKISOURCE_API, data=urllib.parse.urlencode(body).encode(),
                                         headers={"User-Agent": USER_AGENT})
            d = json.loads(urllib.request.urlopen(req, timeout=60).read())
            for p in d["query"]["pages"]:
                cats.setdefault(p["title"], []).extend(c["title"] for c in p.get("categories", []))
            if "continue" not in d:
                break
            body.update(d["continue"])
        time.sleep(0.5)
    return cats


_AUTHORS = None


def _authors():
    """Author registry (service.ws_re.register.authors), loaded once from the repo root."""
    global _AUTHORS
    if _AUTHORS is None:
        sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")))
        from service.ws_re.register.authors import Authors
        _AUTHORS = Authors()
    return _AUTHORS


def _autor_free(info) -> bool:
    """True if every name in the target's {{REAutor|…}} resolves to a registry author with a
    known death year <= FREE_DEATH_YEAR. Unknown name or missing death year => False."""
    line = info["lines"][info["autor_line"]]
    m = re.search(r"\{\{REAutor\|([^{}]*)\}\}", line)
    names = [n.strip() for n in m.group(1).split("|") if n.strip()] if m else []
    if not names:
        return False
    if names == ["OFF"]:
        return True  # {{REAutor|OFF}}: no author, no copyright
    for name in names:
        found = _authors().get_author_by_mapping(name, info["band"])
        if not found or any(a.death is None or a.death > FREE_DEATH_YEAR for a in found):
            return False
    return True


def _target_free(text) -> bool:
    """True if the target block is provably public domain: a numeric TODESJAHR <= cutoff, or
    (TODESJAHR unset/OFF) a REAutor that resolves via the author registry to free authors."""
    try:
        info = target_info(text)
    except (ValueError, TypeError):
        return False
    v = (info["todesjahr"] or "").strip()
    if v.isdigit():
        return int(v) <= FREE_DEATH_YEAR
    return _autor_free(info)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch")
    args = ap.parse_args()
    path = os.path.join(args.batch, "selected.json")
    selected = load_json(path)
    cats = categories([c["title"] for c in selected])
    hits = {t: [c for c in cs if "Wikisource:Gemeinfreiheit" in c] for t, cs in cats.items()}
    texts = load_json(os.path.join(args.batch, "all_wikitext.json"))
    hits = {t: cs for t, cs in hits.items() if cs and not _target_free(texts.get(t))}
    keep = [c for c in selected if c["title"] not in hits]
    save_json(path, keep)
    add_skips(args.batch, "legal_guard", [(t, f"legal guard: {', '.join(cs)}") for t, cs in hits.items()])
    print(f"checked {len(selected)}; removed {len(hits)}; {len(keep)} remain")
    for t, cs in hits.items():
        print(f"  REMOVED {t}: {cs}")
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
