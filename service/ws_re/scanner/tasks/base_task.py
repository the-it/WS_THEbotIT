import re
from abc import abstractmethod
from datetime import timedelta
from typing import Any

import pywikibot

from service.ws_re.template.re_page import RePage
from tools.bots.logger import WikiLogger

SUCCESS = "success"
CHANGED = "changed"


class ReScannerTask:
    # maximum of pages this task is allowed to change per run (the task instance lives for one run),
    # None means unlimited
    MAX_CHANGES: int | None = None

    def __init__(self, wiki: pywikibot.site.BaseSite, logger: WikiLogger, debug: bool = True):
        self.wiki = wiki
        self.debug = debug
        self.logger = logger
        self.re_page: RePage
        self.processed_pages: list[str] = []
        self.changes = 0
        self.timeout = timedelta(minutes=1)
        self.load_task()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass

    @abstractmethod
    def task(self) -> bool:
        pass

    def run(self, re_page: RePage) -> dict[str, bool]:
        self.re_page = re_page
        preprocessed_hash = hash(self.re_page)
        result = {SUCCESS: False, CHANGED: False}
        if self.MAX_CHANGES is not None and self.changes >= self.MAX_CHANGES:
            # limit reached, leave the page untouched
            result[SUCCESS] = True
            return result
        try:
            self.task()
        except pywikibot.exceptions.MaxlagTimeoutError:
            self.logger.error("Maxlag timeout occurred, retries failed.")
        except pywikibot.exceptions.ApiTimeoutError:
            self.logger.error("Timeout occurred, retries failed.")
        except pywikibot.exceptions.OtherPageSaveError as exception:
            # pywikibot wraps a MaxlagTimeoutError during a save (e.g. editEntity) into an OtherPageSaveError
            if isinstance(exception.reason, pywikibot.exceptions.MaxlagTimeoutError):
                self.logger.error("Maxlag timeout occurred, retries failed.")
            else:
                self.logger.exception("Logging a caught exception", exc_info=exception)
        except Exception as exception:  # pylint: disable=broad-except
            self.logger.exception("Logging a caught exception", exc_info=exception)
        else:
            result[SUCCESS] = True
            self.processed_pages.append(re_page.lemma)
        if preprocessed_hash != hash(self.re_page):
            result[CHANGED] = True
            self.changes += 1
        return result

    def load_task(self):
        self.logger.info(f"opening task {self.name}")

    def finish_task(self):
        self.logger.info(f"closing task {self.name}")

    @property
    def name(self) -> str:
        hit = re.search("([A-Z0-9]{4})[A-Za-z]*?Task", str(self.__class__))
        if hit:
            return hit.group(1)
        raise ValueError(f"Class name {self.__class__} has wrong format.")


class ReporterMixin:
    _wiki_page = "Wiki lemma to report to"
    _reason = "Reason to save report page"

    def __init__(self, report_wiki: pywikibot.site.BaseSite):
        self.data: Any = []
        self.report_wiki = report_wiki

    @abstractmethod
    def _build_entry(self):
        pass

    def _data_exists(self) -> bool:
        return bool(self.data)

    def report_data_entries(self):
        if self._data_exists():
            page = pywikibot.Page(self.report_wiki, self._wiki_page)
            page.text = page.text + self._build_entry()
            page.save(self._reason, bot=True)
