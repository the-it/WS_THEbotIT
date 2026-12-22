#!/usr/bin/env python3
"""Step 2: keep the register candidates whose wiki text is short enough (print length unchecked).

Usage: select_short.py <work_dir> <candidates.json> [--bands B ...] [--done done.json]
                       [--min-on-column 3] [--max-chars 340] [--min-chars 30] [--scan-all]

Reads the output of ksch_candidates.py, fetches the wikitext of every candidate (cached in
<work_dir>/texts.json) and keeps those where the REDaten block of the candidate's own band:
- exists, has KEINE_SCHÖPFUNGSHÖHE=OFF, is not `unvollständig`, no `[...]` placeholder, no "am Ende des"
  stub (the real text sits elsewhere) and no second REDaten inside,
- has a cleaned body of --min-chars..--max-chars characters (~5 printed lines = ~250-340 chars).
--done is a JSON list of [band, lemma] already flagged (the register lags behind the wiki).
Writes <work_dir>/short.json (ids, scan file and column position per article) and
<work_dir>/scans_needed.json.
"""
import argparse
import os
import re

from ksch_common import band_block, clean, fetch_texts, load, save, scan_name


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("candidates")
    ap.add_argument("--bands", nargs="*")
    ap.add_argument("--done", default=None)
    ap.add_argument("--min-on-column", type=int, default=3)
    ap.add_argument("--max-chars", type=int, default=340)
    ap.add_argument("--min-chars", type=int, default=30)
    ap.add_argument("--scan-all", action="store_true",
                    help="skip the wikitext filters (unvollständig, length, stubs); only flag must be OFF")
    args = ap.parse_args()
    os.makedirs(args.work, exist_ok=True)

    done = {tuple(x) for x in load(args.done)} if args.done and os.path.exists(args.done) else set()
    rows = [r for r in load(args.candidates)
            if r["on_column"] >= args.min_on_column and (r["band"], r["lemma"]) not in done
            and (not args.bands or r["band"] in args.bands)]
    print(f"{len(rows)} candidates to look at")
    tpath = os.path.join(args.work, "texts.json")
    cache = load(tpath) if os.path.exists(tpath) else {}
    fetch_texts([r["lemma"] for r in rows], cache)
    save(tpath, cache)

    order = {b: i for i, b in enumerate(args.bands or [])}
    out = []
    for r in rows:
        blk = band_block(cache.get(r["lemma"]), r["band"])
        if not blk:
            continue
        head, body, _ = blk
        ks = re.search(r"\|KEINE_SCHÖPFUNGSHÖHE=(\w*)", head)
        k = re.search(r"KORREKTURSTAND=(\w+)", head)
        if ks and ks.group(1) != "OFF":
            continue
        c = clean(body)
        if not args.scan_all:
            if k and k.group(1) == "unvollständig":
                continue
            if "[...]" in body or "am Ende des" in body or "{{REDaten" in body:
                continue
            if not args.min_chars <= len(c) <= args.max_chars:
                continue
        scan, pos = scan_name(r["band"], r["column"])
        out.append(dict(r, body=c, body_len=len(c), korrektur=k.group(1) if k else "", scan=scan, pos=pos))
    out.sort(key=lambda o: (order.get(o["band"], 0), o["band"], o["column"], o["body_len"]))
    for i, o in enumerate(out, 1):
        o["id"] = i
    save(os.path.join(args.work, "short.json"), out)
    save(os.path.join(args.work, "scans_needed.json"), sorted({o["scan"] for o in out}))
    print(f"{len(out)} articles with short text; {len({o['scan'] for o in out})} scan spreads needed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
