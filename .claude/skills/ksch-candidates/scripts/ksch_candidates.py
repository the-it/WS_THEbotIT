"""Candidates for KEINE_SCHÖPFUNGSHÖHE from register data (no PetScan).

Candidate = single-chapter, single-column article, sandwiched between its register
predecessor and successor on the same column (printed before and after on that column),
author(s) resolvable and not yet common free, no_creative_height not yet set,
block exists on the wiki (register entry has a non-empty `history`).
Usage: ksch_candidates.py <out_prefix> [--bands 'XIV,2' 'V A,2' ...]   (no --bands = all issues)
"""
import argparse
import datetime
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from service.ws_re.register.authors import Authors  # noqa: E402

REG = ROOT / "service/ws_re/register/data/registers"
YEAR = datetime.date.today().year
ap = argparse.ArgumentParser()
ap.add_argument("prefix")
ap.add_argument("--bands", nargs="*", default=None)
args = ap.parse_args()
authors = Authors()

rows, unknown, skipped_set = [], [], 0
for f in sorted(REG.glob("*.json")):
    if f.stem.startswith("authors"):
        continue
    band = f.stem.replace("_", ",")
    if args.bands and band not in args.bands:
        continue
    arts = json.load(open(f, encoding="utf-8"))
    by_col = defaultdict(int)
    for a in arts:
        for c in a.get("chapters", []):
            for col in range(c["start"], (c.get("end") or c["start"]) + 1):
                by_col[col] += 1
    for i, a in enumerate(arts):
        ch = a.get("chapters", [])
        if len(ch) != 1 or not ch[0].get("author"):
            continue
        c = ch[0]
        if (c.get("end") or c["start"]) != c["start"]:
            continue
        col = c["start"]
        if not (0 < i < len(arts) - 1):
            continue
        prev, nxt = arts[i - 1], arts[i + 1]
        if not (prev.get("chapters") and nxt.get("chapters")):
            continue
        if prev["chapters"][-1].get("end", prev["chapters"][-1]["start"]) != col or nxt["chapters"][0]["start"] != col:
            continue
        if not a.get("history"):  # no wiki block of this band yet (only register stub)
            continue
        if a.get("no_creative_height"):
            skipped_set += 1
            continue
        found = authors.get_author_by_mapping(c["author"], band)
        if not found:
            unknown.append((band, a["lemma"], col, c["author"]))
            continue
        pd = max(x.year_public_domain for x in found)
        if pd <= YEAR:
            continue
        rows.append({"band": band, "lemma": a["lemma"], "column": col, "author": c["author"],
                     "free_from": pd, "on_column": by_col[col], "proof_read": a.get("proof_read"),
                     "short": a.get("short_description", "")})

rows.sort(key=lambda r: (-r["on_column"], r["band"], r["column"]))
prefix = args.prefix
json.dump(rows, open(prefix + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
with open(prefix + ".tsv", "w", encoding="utf-8") as fh:
    fh.write("band\tcolumn\tlemma\tauthor\tfree_from\ton_column\tproof_read\n")
    for r in rows:
        fh.write(f"{r['band']}\t{r['column']}\t{r['lemma']}\t{r['author']}\t{r['free_from']}\t{r['on_column']}\t{r['proof_read']}\n")
json.dump(unknown, open(prefix + "_unknown_author.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"candidates {len(rows)}; unknown-author sandwiched {len(unknown)}; already KSCH sandwiched {skipped_set}")
