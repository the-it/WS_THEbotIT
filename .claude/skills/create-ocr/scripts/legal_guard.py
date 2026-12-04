#!/usr/bin/env python3
"""Authoritative copyright guard for the selected pages.

Usage: legal_guard.py <batch>

Queries prop=categories through the API (catches template-added categories a
text search misses) for every title in <batch>/selected.json. A page in a
Wikisource:Gemeinfreiheit category is kept only when its target block is provably free
(the category then stems from another block): a numeric TODESJAHR <= current year - 71, or,
with TODESJAHR unset/OFF, a {{REAutor}} whose every name resolves through the author registry
(service.ws_re.register.authors) to authors that are free by the bot's own rule
(Author.year_public_domain: death + 71, else birth + 151).
{{REAutor|OFF}} means no author, so no copyright applies and the page is kept.
An unknown author, or one with neither death nor birth year, drops the page.
Drops are removed from selected.json and recorded in skipped.json. Exit 1 if any.
"""
import argparse
import json
import os
import time
import urllib.parse
import urllib.request

from common import (USER_AGENT, WIKISOURCE_API, add_skips, author_years_free, block_article,
                    load_json, save_json, target_info)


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


def _target_free(text) -> bool:
    """True if the target block is provably public domain. Uses the bot's own classes
    (common.block_article = Article/REAuthor, Authors, Author.year_public_domain): a numeric
    TODESJAHR (target_info already required Article.common_free), else with TODESJAHR
    unset/OFF a {{REAutor}} whose registry authors are all free by death + 71 or, with only a
    birth year known, birth + 151. OFF means no author. Unknown author => not free."""
    try:
        info = target_info(text)
        article = block_article(info["lines"], info["block_start"], info["autor_line"])
    except Exception:
        return False
    if (article["TODESJAHR"].value or "").strip().isdigit():
        return True
    return author_years_free(article)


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
