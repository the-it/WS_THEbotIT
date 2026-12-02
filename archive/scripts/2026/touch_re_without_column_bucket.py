"""Touch (null edit) all RE lemmas which are in none of the sub categories of
'Kategorie:RE:Artikel nach Spalten'.

The touch forces a re-render, so Modul:RE can add the column-count category.
Lemmas for which the module can't determine a bucket (Band R, no SPALTE_START)
stay unsorted and are touched on every run.

Usage: python touch_re_without_column_bucket.py [--dry-run] [--limit N]
"""

import argparse

import pywikibot

from tools.petscan import PetScan

RE_CATEGORY = "Paulys Realencyclopädie der classischen Altertumswissenschaft"
BUCKETS = ["1-2", "3-4", "5-7", "8-12", "13-20", "21-50", "51-100", "101+"]


def get_unsorted_lemmas() -> list[str]:
    searcher = PetScan()
    searcher.set_timeout(900)
    searcher.add_namespace(0)
    searcher.add_positive_category(RE_CATEGORY)
    for bucket in BUCKETS:
        searcher.add_negative_category(f"RE:Artikel nach Spalten {bucket}")
    titles = (title.removeprefix(":").replace("_", " ") for title in PetScan.make_plain_list(searcher.run()))
    # the category also holds non-lemma pages (main page, Bände, Artikelwunsch, ...)
    return [title for title in titles if title.startswith("RE:")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="only list the lemmas, don't touch")
    parser.add_argument("--limit", type=int, help="touch at most N lemmas")
    args = parser.parse_args()

    lemmas = get_unsorted_lemmas()
    if args.limit:
        lemmas = lemmas[: args.limit]
    print(f"{len(lemmas)} lemmas without column bucket")
    if args.dry_run:
        for lemma in lemmas:
            print(lemma)
        return

    wiki = pywikibot.Site(code="de", fam="wikisource", user="THEbotIT")
    wiki.login()
    for idx, lemma in enumerate(lemmas, start=1):
        print(f"{idx}/{len(lemmas)} {lemma}")
        pywikibot.Page(wiki, title=lemma).touch()


if __name__ == "__main__":
    main()
