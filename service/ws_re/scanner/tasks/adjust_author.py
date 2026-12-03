import json
import re
from functools import cache
from pathlib import Path

import pywikibot

from service.ws_re.register.authors import Authors
from service.ws_re.scanner.tasks.base_task import ReScannerTask
from service.ws_re.template.article import Article
from tools.bots.logger import WikiLogger

with open(Path(__file__).parent.joinpath("additional_authors.json"), encoding="utf-8") as additional_authors_json:
    ADDITIONAL_AUTHORS: dict[str, str] = json.load(additional_authors_json)

COMPLEX_AUTHORS: dict[str, str] = {
    "Ernst Hugo Berger": "Berger.",
    "Adolf Berger": "Berger.",
    "Ludo Moritz Hartmann": "Hartmann.",
    "Richard Hartmann": "Hartmann.",
    "Maria Assunta Nagl": "Nagl.",
    "Alfred Nagl": "Nagl.",
    "Alfred Philippson": "Philippson.",
    "Johannes Schmidt (Epigraphiker)": "J. Schmidt.",
    "Johannes Schmidt (Philologe)": "J. Schmidt.",
    "Ernst Schwabe": "Schwabe.",
    "Ludwig Schwabe": "Schwabe.",
    "Hans Schaefer": "Hans Schaefer.",
}


def _to_optional_dot_pattern(value: str) -> str:
    return re.escape(value.rstrip(".")) + r"\.?"


_COMPLEX_AUTHORS_PATTERN = "|".join(_to_optional_dot_pattern(value) for value in set(COMPLEX_AUTHORS.values()))
REGEX_COMPLEX = re.compile(r"\{\{REAutor\|(?P<author>" + _COMPLEX_AUTHORS_PATTERN + r")\}\}")


def get_author_mapping() -> dict[str, str]:
    authors = Authors()
    author_raw_mapping: dict[str, list[str]] = {}
    for author in authors.authors_mapping:
        if isinstance(authors.authors_mapping[author], (dict, list)):
            continue
        if authors.authors_mapping[author] not in author_raw_mapping:
            author_raw_mapping[authors.authors_mapping[author]] = []
        author_raw_mapping[authors.authors_mapping[author]].append(author)
    author_mapping = {}
    for key, value in author_raw_mapping.items():
        value = [item for item in value if item[-1] == "."]
        if len(value) == 1 and value[0][-1] == ".":
            author_mapping[key] = value[0]
        else:
            last_name = f"{key.split(' ')[-1]}."
            name_list = []
            for name in key.split(" ")[0:-1]:
                name_list.append(f"{name[0]}.")
            name_list.append(last_name)
            long_last_name = " ".join(name_list)
            if last_name in value:
                author_mapping[key] = last_name
            elif long_last_name in value:
                author_mapping[key] = long_last_name

    author_mapping.update(ADDITIONAL_AUTHORS)
    author_mapping.update(COMPLEX_AUTHORS)
    return author_mapping


REGEX_BERGER = re.compile(r"\{\{REAutor\|Berger\.?\}\}")


@cache
def _get_authors() -> Authors:
    return Authors()


def _adjust_berger(input_str: str) -> str:
    # "Berger" is ambiguous: Ernst Hugo Berger or Adolf Berger, depending on the band.
    # Only the Adolf Berger bands are resolved here, all others stay with the complex handling.
    if not REGEX_BERGER.search(input_str):
        return input_str
    band = str(Article.from_text(input_str.strip())["BAND"].value)
    if any(author.name == "Adolf Berger" for author in _get_authors().get_author_by_mapping("Berger", band)):
        return REGEX_BERGER.sub("{{REAutor|Adolf Berger.}}", input_str)
    return input_str


def adjust_author(input_str: str, mapping: dict[str, str]) -> str:
    input_str = _adjust_berger(input_str)
    for author, target in mapping.items():
        input_str = input_str.replace(f"{{{{REAutor|{author}}}}}", f"{{{{REAutor|{target}}}}}")
    if REGEX_COMPLEX.search(input_str):
        article = Article.from_text(input_str.strip())
        input_str = REGEX_COMPLEX.sub(r"{{REAutor|\g<author>|" + str(article["BAND"].value) + "}}", input_str)
    return input_str


class ADAUTask(ReScannerTask):
    def __init__(self, wiki: pywikibot.site.BaseSite, logger: WikiLogger, debug: bool = True):
        self.author_mapping = get_author_mapping()
        self.complex_short_names = set(COMPLEX_AUTHORS.values())
        super().__init__(wiki, logger, debug)

    def task(self) -> bool:
        for article in self.re_page:
            if not isinstance(article, Article):
                continue
            if str(article["KORREKTURSTAND"].value) != "unvollständig":
                continue
            author = article.author
            if author.short_string in self.author_mapping:
                author.short_string = self.author_mapping[author.short_string]
            if author.short_string in self.complex_short_names and not author.issue:
                author.issue = str(article["BAND"].value)
        return True
