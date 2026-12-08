#!/usr/bin/env python3
"""Is a printed REAutor signature public domain today? Uses the bot's own Authors registry.

Usage: check_author_free.py <BAND> <REAutor string> [<REAutor string> ...]
e.g.   check_author_free.py "XX,1" "Stein." "M. C. van der Kolf."

For each signature it prints every registry author the mapping resolves to, with
death/birth year and year_public_domain, and a verdict (FREE / PROTECTED / UNKNOWN).
Exit code 0 only if every signature is FREE. Use it for author-changing REAutor fixes
and for second signatures instead of holding the article: decide from this output.
UNKNOWN (no registry hit, or no life dates) and PROTECTED stay on hold / are reported.
"""
import datetime
import sys

from common import _repo_modules


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    band = sys.argv[1]
    _, authors = _repo_modules()
    year = datetime.date.today().year
    ok = True
    for sig in sys.argv[2:]:
        found = authors.get_author_by_mapping(sig, band)
        if not found:
            print(f"{sig!r} (BAND {band}): UNKNOWN - no registry author for this mapping")
            ok = False
            continue
        for a in found:
            pd = a.year_public_domain
            verdict = "FREE" if pd <= year else "PROTECTED"
            if pd > year:
                ok = False
            print(f"{sig!r} (BAND {band}): {a.name} death={a.death} birth={a.birth} "
                  f"public_domain_from={pd} -> {verdict}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
