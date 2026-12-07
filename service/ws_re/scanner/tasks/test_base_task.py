# pylint: disable=broad-exception-raised
# mypy: ignore-errors
from datetime import datetime
from unittest import TestCase

import pywikibot
from testfixtures import LogCapture, compare

from service.ws_re.scanner.base import ReScannerTask
from service.ws_re.template.re_page import RePage
from tools.bots.logger import WikiLogger
from tools.test import PageMock


class TaskTestCase(TestCase):
    def setUp(self):
        self.page_mock = PageMock()
        self.logger = WikiLogger(bot_name="Test", start_time=datetime(2000, 1, 1), log_to_screen=False)


class TestReScannerTask(TaskTestCase):
    class NAMETask(ReScannerTask):
        def task(self):
            pass

    class NAM1Task(ReScannerTask):
        def task(self):
            pass

    class NAMEMoreExplanationTask(ReScannerTask):
        def task(self):
            pass

    def test_name(self):
        bot = self.NAMETask(None, WikiLogger(bot_name="Test", start_time=datetime(2000, 1, 1), log_to_screen=False))
        self.assertEqual("NAME", bot.name)
        bot = self.NAMEMoreExplanationTask(
            None, WikiLogger(bot_name="Test", start_time=datetime(2000, 1, 1), log_to_screen=False)
        )
        self.assertEqual("NAME", bot.name)
        bot = self.NAM1Task(None, WikiLogger(bot_name="Test", start_time=datetime(2000, 1, 1), log_to_screen=False))
        self.assertEqual("NAM1", bot.name)

    class MINITask(ReScannerTask):
        def task(self):
            return True

    def test_init_and_delete(self):
        with LogCapture() as log_catcher:
            task = self.MINITask(None, self.logger)
            log_catcher.check(("Test", "INFO", "opening task MINI"))
            log_catcher.clear()
            task.finish_task()
            log_catcher.check(("Test", "INFO", "closing task MINI"))

    def test_process_task(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with self.MINITask(None, self.logger) as task:
            result = task.run(re_page)
        self.assertTrue(result["success"])
        self.assertFalse(result["changed"])

    class MINIAlterTask(ReScannerTask):
        def task(self):
            self.re_page[0].text = "text2"

    def test_process_task_alter_text(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with self.MINIAlterTask(None, self.logger) as task:
            result = task.run(re_page)
        self.assertTrue(result["success"])
        self.assertTrue(result["changed"])

    class LIMITask(ReScannerTask):
        MAX_CHANGES = 2

        def task(self):
            self.re_page[0].text = "text2"

    def test_max_changes(self):
        with self.LIMITask(None, self.logger) as task:
            for expected_changed in (True, True, False, False):
                self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
                result = task.run(RePage(self.page_mock))
                compare({"success": True, "changed": expected_changed}, result)
        compare(2, task.changes)
        compare(2, len(task.processed_pages))

    def test_no_max_changes_by_default(self):
        with self.MINIAlterTask(None, self.logger) as task:
            for _ in range(30):
                self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
                compare({"success": True, "changed": True}, task.run(RePage(self.page_mock)))

    class EXCETask(ReScannerTask):
        def task(self):
            raise Exception("Buuuh")  # noqa: TRY002 -- deliberately generic, exercises the broad except Exception

    def test_execute_with_exception(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with LogCapture() as log_catcher:
            with self.EXCETask(None, self.logger) as task:
                result = task.run(re_page)
            log_catcher.check(("Test", "INFO", "opening task EXCE"), ("Test", "ERROR", "Logging a caught exception"))
        self.assertFalse(result["success"])
        self.assertFalse(result["changed"])

    class EXCEAlteredTask(ReScannerTask):
        def task(self):
            self.re_page[0].text = "text2"
            raise Exception("Buuuh")  # noqa: TRY002 -- deliberately generic, exercises the broad except Exception

    def test_execute_with_exception_altered(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with LogCapture(), self.EXCEAlteredTask(None, self.logger) as task:
            result = task.run(re_page)
        self.assertFalse(result["success"])
        self.assertTrue(result["changed"])

    class MXLGTask(ReScannerTask):
        def task(self):
            raise pywikibot.exceptions.MaxlagTimeoutError("maxlag exceeded")

    def test_execute_with_maxlag_timeout(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with LogCapture() as log_catcher:
            with self.MXLGTask(None, self.logger) as task:
                result = task.run(re_page)
            log_catcher.check(
                ("Test", "INFO", "opening task MXLG"), ("Test", "ERROR", "Maxlag timeout occurred, retries failed.")
            )
        self.assertFalse(result["success"])
        self.assertFalse(result["changed"])

    class MXLWTask(ReScannerTask):
        def task(self):
            raise pywikibot.exceptions.OtherPageSaveError(
                self.re_page.page, pywikibot.exceptions.MaxlagTimeoutError("maxlag exceeded")
            )

    def test_execute_with_wrapped_maxlag_timeout(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with LogCapture() as log_catcher:
            with self.MXLWTask(None, self.logger) as task:
                result = task.run(re_page)
            log_catcher.check(
                ("Test", "INFO", "opening task MXLW"), ("Test", "ERROR", "Maxlag timeout occurred, retries failed.")
            )
        self.assertFalse(result["success"])
        self.assertFalse(result["changed"])

    class OPSETask(ReScannerTask):
        def task(self):
            raise pywikibot.exceptions.OtherPageSaveError(self.re_page.page, "something else")

    def test_execute_with_other_page_save_error(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with LogCapture() as log_catcher:
            with self.OPSETask(None, self.logger) as task:
                result = task.run(re_page)
            log_catcher.check(("Test", "INFO", "opening task OPSE"), ("Test", "ERROR", "Logging a caught exception"))
        self.assertFalse(result["success"])
        self.assertFalse(result["changed"])

    def test_register_processed_title(self):
        self.page_mock.title_str = "RE:Page"
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page = RePage(self.page_mock)
        with LogCapture():
            # page successful processed
            with self.MINITask(None, self.logger) as task:
                self.assertEqual([], task.processed_pages)
                task.run(re_page)
            self.assertEqual(["RE:Page"], task.processed_pages)
            # page not complete processed
            with self.EXCETask(None, self.logger) as task:
                self.assertEqual([], task.processed_pages)
                task.run(re_page)
            self.assertEqual([], task.processed_pages)

    class ALNAAltereNotAllTask(ReScannerTask):
        def task(self):
            self.re_page[0].text = self.re_page[0].text.replace("text", "other stuff")

    def test_process_two_tasks_alter_one(self):
        self.page_mock.text = "{{REDaten}}\ntext\n{{REAutor|Autor.}}"
        re_page1 = RePage(self.page_mock)
        self.page_mock.text = "{{REDaten}}\nother stuff\n{{REAutor|Autor.}}"
        re_page2 = RePage(self.page_mock)
        with LogCapture(), self.ALNAAltereNotAllTask(None, self.logger) as task:
            compare({"success": True, "changed": True}, task.run(re_page1))
            compare({"success": True, "changed": False}, task.run(re_page2))
