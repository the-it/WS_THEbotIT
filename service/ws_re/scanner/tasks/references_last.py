import re

from service.ws_re.scanner.tasks.base_task import ReScannerTask
from service.ws_re.template.article import Article

# optional heading ("== Anmerkungen (Wikisource) ==" or "<u>Anmerkung WS:</u><br />") followed by <references>
REFERENCES_BLOCK = re.compile(
    r"(?:^[ \t]*=+[^=\n]*Anmerkung[^=\n]*=+[ \t]*\n|<u>Anmerkung[^<\n]*</u>[ \t]*<br\s*/?>[ \t]*\n?)?"
    r"[ \t]*(?:<references[^>/]*/>|<references[^>/]*>.*?</references>)",
    re.MULTILINE | re.DOTALL,
)
CATEGORY_ONLY = re.compile(r"(?:\s*\[\[Kategorie:[^\]]*\]\])+\s*")


class REFLTask(ReScannerTask):
    """
    The references block (== Anmerkungen (Wikisource) == <references />) belongs at the very end of the page.
    If it got caught between two articles, move it behind the last article.

    Scoped to MAX_CHANGES pages per run (one run per night), the task instance lives for one run.
    """

    MAX_CHANGES = 20

    def __init__(self, *args, **kwargs):
        self.changes = 0
        super().__init__(*args, **kwargs)

    def task(self):
        if self.changes >= self.MAX_CHANGES:
            return
        items = self.re_page._article_list  # pylint: disable=protected-access
        # the references have to be placed behind the last content, trailing category strings don't count
        last_content = max(
            (idx for idx, item in enumerate(items) if isinstance(item, Article) or not CATEGORY_ONLY.fullmatch(item)),
            default=-1,
        )
        misplaced = [
            idx for idx, item in enumerate(items[:last_content] if last_content > 0 else []) if self._has_block(item)
        ]
        if not misplaced:
            return
        # a block that is already at the end makes every other one a duplicate
        block_at_end = self._has_block(items[last_content])
        found_block = ""
        for idx in misplaced:
            text = items[idx]
            match = REFERENCES_BLOCK.search(text)
            if not found_block:
                found_block = match.group(0).strip()
            cleaned = (text[: match.start()] + text[match.end() :]).strip()
            if cleaned:
                items[idx] = cleaned
            else:
                items[idx] = ""
        if not block_at_end:
            items.insert(last_content + 1, found_block)
        self.re_page.clean_articles()
        self.changes += 1

    @staticmethod
    def _has_block(item: Article | str) -> bool:
        return isinstance(item, str) and bool(REFERENCES_BLOCK.search(item))
