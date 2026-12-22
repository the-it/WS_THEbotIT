#!/usr/bin/env python3
"""Step 7 (only after the user approved the page): set KEINE_SCHÖPFUNGSHÖHE=ON on the wiki.

Usage: apply_flags.py <work_dir> dry|save [--exclude LEMMA ...] [--done done.json]

Reads <work_dir>/ok_final.json. For each article the REDaten block whose BAND matches is
edited (only the |KEINE_SCHÖPFUNGSHÖHE=OFF line); anything unexpected is SKIPped and reported.
Runs as the bot account THEbotIT through pywikibot (OAuth from ~/.pywikibot/user-config.py).
`save` appends every saved [band, lemma] to --done (the register lags behind the wiki, so
select_short.py needs this list to not offer them again). Run `dry` first. NEVER without the
user's explicit approval of the list; the flag is the user's decision per article.
"""
import argparse
import os
import re

import pywikibot

from ksch_common import load, save


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("mode", choices=["dry", "save"])
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--done", default=None)
    args = ap.parse_args()
    items = [o for o in load(os.path.join(args.work, "ok_final.json")) if o["lemma"] not in args.exclude]
    site = pywikibot.Site("de", "wikisource")
    site.login()
    assert site.user() == "THEbotIT", site.user()
    saved, counts = [], {}
    for s in items:
        title = "RE:" + s["lemma"]
        page = pywikibot.Page(site, title)
        if not page.exists():
            status = "SKIP missing"
        else:
            parts = re.split(r"(?=\{\{REDaten)", page.text)
            hit = [i for i, b in enumerate(parts)
                   if re.search(r"^\|BAND=" + re.escape(s["band"]) + r"\s*$", b.partition("}}")[0], re.M)]
            if len(hit) != 1:
                status = f"SKIP block matches={len(hit)}"
            else:
                head, sep, rest = parts[hit[0]].partition("}}")
                vals = re.findall(r"^\|KEINE_SCHÖPFUNGSHÖHE=(\w*)\s*$", head, re.M)
                if vals == ["ON"]:
                    status = "NOCHANGE already ON"
                elif vals != ["OFF"]:
                    status = f"SKIP ksch values={vals}"
                else:
                    parts[hit[0]] = re.sub(r"^\|KEINE_SCHÖPFUNGSHÖHE=OFF\s*$", "|KEINE_SCHÖPFUNGSHÖHE=ON", head,
                                           count=1, flags=re.M) + sep + rest
                    if args.mode == "save":
                        page.text = "".join(parts)
                        page.save(summary="KEINE_SCHÖPFUNGSHÖHE=ON (Kurzartikel, höchstens 5 Zeilen)", minor=False)
                        saved.append([s["band"], s["lemma"]])
                        status = "SAVED"
                    else:
                        status = "WOULD CHANGE"
        counts[status.split()[0]] = counts.get(status.split()[0], 0) + 1
        print(title, status, sep="\t")
    print(counts)
    if saved and args.done:
        old = load(args.done) if os.path.exists(args.done) else []
        save(args.done, old + saved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
