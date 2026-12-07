# pylint: disable=protected-access
import contextlib
import os
import shutil
from pathlib import Path
from unittest import TestCase, mock

from service.ws_re.register.authors import Authors
from service.ws_re.register.lemma import Lemma, LemmaDict
from service.ws_re.register.repo import DataRepo
from service.ws_re.volumes import Volume

PATH_MOCK_DATA = Path(__file__).parent.joinpath("mock_data")


def make_lemma(lemma_dict: LemmaDict, volume_name: str = "I,1", authors: Authors | None = None) -> Lemma:
    """A Lemma from the dict of a register file, the name is optional. Authors are mocked by default."""
    volume = Volume(name=volume_name, year=1893, data_item="Q1")
    return Lemma.from_dict({"lemma": "lemma", **lemma_dict}, volume, authors or mock.Mock())


def copy_tst_data(source: str, destination: str):
    base_path = Path(__file__).parent
    shutil.copy(
        str(base_path.joinpath("test_data/register_stubs").joinpath(source + ".json")),
        str(PATH_MOCK_DATA.joinpath(destination + ".json")),
    )


def clear_tst_path(renew_path=True):
    with contextlib.suppress(FileNotFoundError):
        shutil.rmtree(PATH_MOCK_DATA)
    if renew_path:
        os.mkdir(PATH_MOCK_DATA)


class BaseTestRegister(TestCase):
    @classmethod
    def setUpClass(cls):
        DataRepo.mock_data(True)
        clear_tst_path()
        copy_tst_data("authors", "authors")
        copy_tst_data("authors_mapping", "authors_mapping")

    @classmethod
    def tearDownClass(cls):
        clear_tst_path(renew_path=False)
        DataRepo.mock_data(False)
