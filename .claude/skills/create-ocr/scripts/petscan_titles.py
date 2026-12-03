#!/usr/bin/env python3
"""Fetch the create-ocr worklist and write titles (spaces, not underscores).

Usage: petscan_titles.py <out_titles.txt> [--json <petscan.json>] [--limit N] [--first-bucket B]

Queries PetScan live, one column-count bucket at a time, shortest articles first:
category `RE:OCR möglich` AND `RE:Artikel nach Spalten <bucket>` (ns 0). The raw
response of each bucket is stored next to the output as petscan_<bucket>.json.

The query has no negative categories, so every hit is filtered afterwards through the
API (prop=categories): pages in a `Wikisource:Gemeinfreiheit …` category (authors not yet
free; copyright guard) or in `RE:Stammdaten überprüfen` (unverified metadata) are dropped.
Only the survivors count. If a bucket leaves fewer than --limit titles, the next larger
bucket is queried and appended, until --limit titles are collected or the buckets run out.
Selection is shortest-first later (select_candidates.py), so fetch a few hundred.

--json <dump> skips the live query and reads one existing PetScan JSON dump (still filtered).
--first-bucket starts at a larger bucket (e.g. 5-7) when the smaller ones are known to be empty.
"""
import argparse
import json
import os
import urllib.parse
import urllib.request

from common import USER_AGENT, load_json
from legal_guard import categories

PETSCAN_BASE = "https://petscan.wmcloud.org/"
BUCKETS = ["1-2", "3-4", "5-7", "8-12", "13-20", "21-50", "51-100", "101+"]
# Gemeinfreiheit is NOT excluded here: select_candidates.py checks the target block's TODESJAHR
EXCLUDE_CATS = ("RE:Stammdaten überprüfen",)


def petscan_url(bucket: str) -> str:
    params = {
        "categories": f"RE:Artikel nach Spalten {bucket}\nRE:OCR möglich",
        "depth": "1", "sortby": "title", "language": "de", "project": "wikisource",
        "ns[0]": "1", "output_compatability": "catscan", "format": "json", "doit": "",
    }
    return PETSCAN_BASE + "?" + urllib.parse.urlencode(params)


def dump_titles(data) -> list[str]:
    return [it["title"].replace("_", " ") for it in data["*"][0]["a"]["*"]]


def drop_ineligible(titles: list[str]) -> list[str]:
    """Remove Stammdaten-unverified pages (API category check)."""
    cats = categories(titles)
    keep = [t for t in titles
            if not any(any(x in c for x in EXCLUDE_CATS) for c in cats.get(t, []))]
    print(f"  {len(titles)} hits; {len(titles) - len(keep)} dropped (Stammdaten überprüfen); {len(keep)} remain")
    return keep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--json", help="existing PetScan JSON dump instead of a live query")
    ap.add_argument("--limit", type=int, default=600, help="stop once this many eligible titles are collected")
    ap.add_argument("--first-bucket", default=BUCKETS[0], choices=BUCKETS)
    args = ap.parse_args()
    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)

    collected: list[str] = []
    if args.json:
        print(f"dump {args.json}")
        collected = drop_ineligible(dump_titles(load_json(args.json)))
    else:
        for bucket in BUCKETS[BUCKETS.index(args.first_bucket):]:
            print(f"bucket {bucket}")
            req = urllib.request.Request(petscan_url(bucket), headers={"User-Agent": USER_AGENT})
            raw = urllib.request.urlopen(req, timeout=300).read()
            with open(os.path.join(out_dir, f"petscan_{bucket}.json"), "wb") as fh:
                fh.write(raw)
            seen = set(collected)
            collected += [t for t in drop_ineligible(dump_titles(json.loads(raw))) if t not in seen]
            if len(collected) >= args.limit:
                break
    titles = collected[:args.limit]
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("".join(t + "\n" for t in titles))
    print(f"worklist: {len(collected)} eligible titles; wrote {len(titles)} to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
