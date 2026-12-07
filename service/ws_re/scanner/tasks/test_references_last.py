from testfixtures import compare

from service.ws_re.scanner.tasks.references_last import REFLTask
from service.ws_re.scanner.tasks.test_base_task import TaskTestCase
from service.ws_re.template.re_page import RePage

ARTICLE_1 = """{{REDaten
}}
text one
{{REAutor|Autor.}}"""
ARTICLE_2 = """{{REDaten
|NACHTRAG=ON
}}
text two
{{REAutor|Autor.}}"""
BLOCK = """== Anmerkungen (Wikisource) ==
<references />"""


class TestREFLTask(TaskTestCase):
    def _run(self, text: str):
        self.page_mock.text = text
        re_page = RePage(self.page_mock)
        task = REFLTask(None, self.logger)
        return task.run(re_page), re_page

    def _normalized(self, text: str) -> str:
        self.page_mock.text = text
        return str(RePage(self.page_mock))

    def test_block_already_last(self):
        result, _ = self._run(f"{ARTICLE_1}\n{ARTICLE_2}\n{BLOCK}")
        compare({"success": True, "changed": False}, result)

    def test_no_block(self):
        result, _ = self._run(f"{ARTICLE_1}\n{ARTICLE_2}")
        compare({"success": True, "changed": False}, result)

    def test_block_between_articles(self):
        result, re_page = self._run(f"{ARTICLE_1}\n{BLOCK}\n{ARTICLE_2}")
        compare({"success": True, "changed": True}, result)
        compare(self._normalized(f"{ARTICLE_1}\n{ARTICLE_2}\n{BLOCK}"), str(re_page))

    def test_block_between_articles_before_categories(self):
        result, re_page = self._run(f"{ARTICLE_1}\n{BLOCK}\n{ARTICLE_2}\n[[Kategorie:Foo]]")
        compare({"success": True, "changed": True}, result)
        compare(self._normalized(f"{ARTICLE_1}\n{ARTICLE_2}\n{BLOCK}\n[[Kategorie:Foo]]"), str(re_page))

    def test_block_with_other_text_keeps_text(self):
        result, re_page = self._run(f"{ARTICLE_1}\nsome note\n{BLOCK}\n{ARTICLE_2}")
        compare({"success": True, "changed": True}, result)
        compare(self._normalized(f"{ARTICLE_1}\nsome note\n{ARTICLE_2}\n{BLOCK}"), str(re_page))

    def test_old_style_block(self):
        old = "<u>Anmerkung WS:</u><br /><references/>"
        result, re_page = self._run(f"{ARTICLE_1}\n{old}\n{ARTICLE_2}")
        compare({"success": True, "changed": True}, result)
        compare(self._normalized(f"{ARTICLE_1}\n{ARTICLE_2}\n{old}"), str(re_page))

    def test_limited_to_max_changes_per_run(self):
        task = REFLTask(None, self.logger)
        text = f"{ARTICLE_1}\n{BLOCK}\n{ARTICLE_2}"
        for _ in range(REFLTask.MAX_CHANGES):
            self.page_mock.text = text
            compare({"success": True, "changed": True}, task.run(RePage(self.page_mock)))
        self.page_mock.text = text
        compare({"success": True, "changed": False}, task.run(RePage(self.page_mock)))

    def test_duplicate_block_removed(self):
        result, re_page = self._run(f"{ARTICLE_1}\n{BLOCK}\n{ARTICLE_2}\n{BLOCK}")
        compare({"success": True, "changed": True}, result)
        compare(self._normalized(f"{ARTICLE_1}\n{ARTICLE_2}\n{BLOCK}"), str(re_page))
