# pylint: disable=protected-access,no-self-use
import json
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

from PIL import Image, ImageFont
from pywikibot.exceptions import APIError
from testfixtures import compare

from service.ws_re.register.authors import Authors
from service.ws_re.register.registers import Registers
from service.ws_re.register.statistic.picture import (
    COLOR_BLACK,
    COLOR_ERFASST,
    COLOR_FERTIG,
    COLOR_KORRIGIERT,
    COLOR_UNKORRIGIERT,
    COLOR_WHITE,
    HEADER_HEIGHT,
    LABEL_WIDTH,
    LINE_HEIGHT,
    ProofReadPicture,
)
from service.ws_re.register.test_base import BaseTestRegister, copy_tst_data
from service.ws_re.register.test_base import make_lemma as _make_lemma
from service.ws_re.volumes import Volume


def make_lemma(lemma_dict, volume_name: str = "I,1"):
    return _make_lemma(lemma_dict, volume_name, Authors())


class TestUpdate(BaseTestRegister):
    def setUp(self):
        self.logger = mock.Mock()
        self.picture = ProofReadPicture(mock.Mock(), self.logger, mock.Mock(), date(2026, 11, 7))

    def _update(self, upload_error: Exception | None) -> mock.Mock:
        with (
            mock.patch.object(self.picture, "create"),
            mock.patch("service.ws_re.register.statistic.picture.FilePage") as file_page_mock,
        ):
            file_page_mock.return_value.upload.side_effect = upload_error
            self.picture.update()
        return file_page_mock

    def test_uploads_the_picture(self):
        file_page_mock = self._update(None)
        # the picture of the year of the day
        compare(self.picture.commons, file_page_mock.call_args.args[0])
        compare("File:Pauly-Wissowa stats overview 2026.png", file_page_mock.call_args.args[1])
        compare(1, file_page_mock.return_value.upload.call_count)

    def test_unchanged_picture_is_up_to_date(self):
        self._update(APIError("fileexists-no-change", "The upload is an exact duplicate"))
        self.logger.info.assert_called_with("Pauly-Wissowa stats overview 2026.png is up to date.")

    def test_redirect_to_identical_picture_is_skipped(self):
        self._update(APIError("fileexists-shared-forbidden", "A file with this name already exists"))
        self.logger.warning.assert_called_with(
            "Pauly-Wissowa stats overview 2026.png is a redirect to an identical picture, skip the upload."
        )

    def test_uploads_the_picture_of_a_volume(self):
        with (
            mock.patch.object(self.picture, "create_volume") as create_mock,
            mock.patch("service.ws_re.register.statistic.picture.FilePage") as file_page_mock,
        ):
            self.picture.update_volume("VIII,1")
        compare("VIII,1", create_mock.call_args.args[0])
        compare("File:Pauly-Wissowa stats overview VIII,1.png", file_page_mock.call_args.args[1])
        compare(1, file_page_mock.return_value.upload.call_count)

    def test_other_upload_errors_are_raised(self):
        with self.assertRaises(APIError):
            self._update(APIError("permissiondenied", "no"))


class TestPublicDomainYear(BaseTestRegister):
    def setUp(self):
        self.picture = ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock())

    def test_no_creative_height_short_circuits(self):
        # year_public_domain of Herman Abel (death 1998) would be 2069, but no_creative_height bypasses the author
        # check.
        lemma = make_lemma(
            {
                "no_creative_height": True,
                "chapters": [{"start": 1, "author": "Abel"}],
            }
        )
        compare(0, self.picture._public_domain_year(lemma))

    def test_no_chapters(self):
        compare(0, self.picture._public_domain_year(make_lemma({"chapters": []})))

    def test_chapter_without_author(self):
        lemma = make_lemma({"chapters": [{"start": 1}]})
        compare(0, self.picture._public_domain_year(lemma))

    def test_unknown_author(self):
        # Unmapped author yields no Author objects.
        lemma = make_lemma({"chapters": [{"start": 1, "author": "Unknown"}]})
        compare(0, self.picture._public_domain_year(lemma))

    def test_author(self):
        # Abert death 1927 + 71 = 1998.
        lemma = make_lemma({"chapters": [{"start": 1, "author": "Abert"}]})
        compare(1998, self.picture._public_domain_year(lemma))

    def test_max_year_is_used_across_chapters(self):
        # Abert (1998 PD) plus Abel (2069 PD) → max is 2069.
        lemma = make_lemma(
            {
                "chapters": [
                    {"start": 1, "author": "Abert"},
                    {"start": 2, "author": "Abel"},
                ]
            }
        )
        compare(2069, self.picture._public_domain_year(lemma))

    def test_volume_specific_mapping_is_respected(self):
        # For volume "XVI,1" the "Abel" mapping resolves to Abel_XVI,1 (death 1987 → PD 2058).
        lemma = make_lemma({"chapters": [{"start": 1, "author": "Abel"}]}, "XVI,1")
        compare(2058, self.picture._public_domain_year(lemma))


class TestColorForLemma(BaseTestRegister):
    def setUp(self):
        self.picture = ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock())

    def test_proof_read_3_is_fertig(self):
        compare(COLOR_FERTIG, self.picture._color_for_lemma(make_lemma({"history": {"3": "200101"}})))

    def test_proof_read_2_is_korrigiert(self):
        compare(COLOR_KORRIGIERT, self.picture._color_for_lemma(make_lemma({"history": {"2": "200101"}})))

    def test_proof_read_1_is_unkorrigiert(self):
        lemma = make_lemma({"history": {"1": "200101"}, "no_creative_height": True})
        compare(COLOR_UNKORRIGIERT, self.picture._color_for_lemma(lemma))

    def test_proof_read_1_not_public_domain_is_unkorrigiert(self):
        lemma = make_lemma({"history": {"1": "200101"}, "chapters": [{"start": 1, "author": "Abel"}]})
        compare(COLOR_UNKORRIGIERT, self.picture._color_for_lemma(lemma))

    def test_proof_read_0_public_domain_is_erfasst(self):
        lemma = make_lemma({"history": {"0": "200101"}, "chapters": [{"start": 1, "author": "Abert"}]})
        compare(COLOR_ERFASST, self.picture._color_for_lemma(lemma))

    def test_proof_read_0_not_public_domain_is_protected(self):
        # Abel enters the public domain in 2069
        lemma = make_lemma({"history": {"0": "200101"}, "chapters": [{"start": 1, "author": "Abel"}]})
        picture = ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock(), date(2068, 6, 1))
        compare((129, 160, 226), picture._color_for_lemma(lemma))
        # a year later the lemma is in the public domain
        picture = ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock(), date(2069, 1, 1))
        compare(COLOR_ERFASST, picture._color_for_lemma(lemma))

    def test_color_protected_gradient(self):
        # entering the public domain next year: the area color of erfasst in the chart (#81a0e2)
        compare((129, 160, 226), ProofReadPicture._color_protected(1))
        # in the middle of the gradient it is lighter
        compare((178, 197, 237), ProofReadPicture._color_protected(30))
        # at the end of the gradient and later: the lightest tone
        compare((228, 235, 249), ProofReadPicture._color_protected(60))
        compare((228, 235, 249), ProofReadPicture._color_protected(100))

    def test_latest_state_of_history_is_used(self):
        # the proof_read property is ignored, the history decides
        lemma = make_lemma({"proof_read": 3, "history": {"0": "070101", "1": "080101", "2": "090101"}})
        compare(COLOR_KORRIGIERT, self.picture._color_for_lemma(lemma))

    def test_missing_proof_read_falls_through_to_black(self):
        compare(COLOR_BLACK, self.picture._color_for_lemma(make_lemma({})))

    def test_state_at_the_day_is_used(self):
        lemma = make_lemma({"history": {"0": "070101", "1": "080101", "2": "090101"}})
        compare(
            COLOR_BLACK,
            ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock(), date(2006, 12, 31))._color_for_lemma(lemma),
        )
        compare(
            COLOR_ERFASST,
            ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock(), date(2007, 1, 1))._color_for_lemma(lemma),
        )
        compare(
            COLOR_UNKORRIGIERT,
            ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock(), date(2008, 6, 1))._color_for_lemma(lemma),
        )
        compare(COLOR_KORRIGIERT, ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock())._color_for_lemma(lemma))


class TestBuildRowArticles(BaseTestRegister):
    def setUp(self):
        self.picture = ProofReadPicture(mock.Mock(), mock.Mock(), mock.Mock())

    def test_skips_lemmas_without_chapters(self):
        result = self.picture._build_row_articles([make_lemma({"chapters": []})], 1, 3)
        compare([[], [], []], result)

    def test_assigns_color_to_columns_in_span(self):
        lemma = make_lemma(
            {
                "history": {"3": "200101"},
                "chapters": [{"start": 2, "end": 3, "author": "Abert"}],
            }
        )
        result = self.picture._build_row_articles([lemma], 1, 5)
        compare([[], [COLOR_FERTIG], [COLOR_FERTIG], [], []], result)

    def test_uses_start_when_end_missing_and_no_following_span(self):
        # Open-ended last chapter with no following span → extends to volume_end.
        lemma = make_lemma(
            {
                "history": {"2": "200101"},
                "chapters": [{"start": 2, "author": "Abert"}],
            }
        )
        result = self.picture._build_row_articles([lemma], 1, 5)
        compare([[], [COLOR_KORRIGIERT], [COLOR_KORRIGIERT], [COLOR_KORRIGIERT], [COLOR_KORRIGIERT]], result)

    def test_open_ended_span_clipped_to_next_span_start(self):
        first = make_lemma({"history": {"2": "200101"}, "chapters": [{"start": 1, "author": "Abert"}]})
        second = make_lemma({"history": {"3": "200101"}, "chapters": [{"start": 4, "end": 4, "author": "Abert"}]})
        result = self.picture._build_row_articles([first, second], 1, 5)
        compare(
            [[COLOR_KORRIGIERT], [COLOR_KORRIGIERT], [COLOR_KORRIGIERT], [COLOR_FERTIG], []],
            result,
        )

    def test_open_ended_span_does_not_swallow_co_starting_long_span(self):
        # Regression: an open-ended lemma at column 5 must not be extended through a
        # closed span that begins on the same column.
        open_ended = make_lemma({"history": {"2": "200101"}, "chapters": [{"start": 5, "author": "Abert"}]})
        long_span = make_lemma(
            {
                "history": {"3": "200101"},
                "chapters": [{"start": 5, "end": 9, "author": "Abert"}],
            }
        )
        result = self.picture._build_row_articles([open_ended, long_span], 1, 10)
        compare(
            [
                [],
                [],
                [],
                [],
                [COLOR_KORRIGIERT, COLOR_FERTIG],
                [COLOR_FERTIG],
                [COLOR_FERTIG],
                [COLOR_FERTIG],
                [COLOR_FERTIG],
                [],
            ],
            result,
        )

    def test_open_ended_span_blocked_by_long_closed_starting_earlier_in_sort(self):
        # Regression for S XI: when a long closed span shares the open-ended span's
        # start column AND was input first (so it sorts before the open span), the
        # open span must still be clamped to its own start — not extended across the
        # closed article's body to the next sorted neighbour.
        long_span = make_lemma(
            {
                "history": {"3": "200101"},
                "chapters": [{"start": 5, "end": 9, "author": "Abert"}],
            }
        )
        open_ended = make_lemma({"history": {"2": "200101"}, "chapters": [{"start": 5, "author": "Abert"}]})
        far = make_lemma({"history": {"3": "200101"}, "chapters": [{"start": 12, "end": 12, "author": "Abert"}]})
        # Order matters: long_span first ensures it sorts before open_ended at col 5.
        result = self.picture._build_row_articles([long_span, open_ended, far], 1, 13)
        expected = [
            [],
            [],
            [],
            [],
            [COLOR_FERTIG, COLOR_KORRIGIERT],  # col 5 — both articles begin here
            [COLOR_FERTIG],
            [COLOR_FERTIG],
            [COLOR_FERTIG],
            [COLOR_FERTIG],  # cols 6–9 — long span only
            [],
            [],  # cols 10–11 — gap
            [COLOR_FERTIG],  # col 12 — far span
            [],  # col 13
        ]
        compare(expected, result)

    def test_overlapping_spans_stack_colors(self):
        first = make_lemma({"history": {"3": "200101"}, "chapters": [{"start": 1, "end": 3, "author": "Abert"}]})
        second = make_lemma({"history": {"2": "200101"}, "chapters": [{"start": 2, "end": 4, "author": "Abert"}]})
        result = self.picture._build_row_articles([first, second], 1, 4)
        compare(
            [[COLOR_FERTIG], [COLOR_FERTIG, COLOR_KORRIGIERT], [COLOR_FERTIG, COLOR_KORRIGIERT], [COLOR_KORRIGIERT]],
            result,
        )

    def test_columns_outside_volume_window_are_clipped(self):
        # Span 1..10 but window only covers columns 3..5.
        lemma = make_lemma({"history": {"3": "200101"}, "chapters": [{"start": 1, "end": 10, "author": "Abert"}]})
        result = self.picture._build_row_articles([lemma], 3, 3)
        compare([[COLOR_FERTIG], [COLOR_FERTIG], [COLOR_FERTIG]], result)

    def test_multiple_chapters_use_widest_extent(self):
        lemma = make_lemma(
            {
                "history": {"3": "200101"},
                "chapters": [
                    {"start": 4, "end": 4, "author": "Abert"},
                    {"start": 4, "end": 5, "author": "Abert"},
                ],
            }
        )
        result = self.picture._build_row_articles([lemma], 1, 6)
        compare([[], [], [], [COLOR_FERTIG], [COLOR_FERTIG], []], result)


class TestLoadFont:
    def test_returns_a_font_object(self):
        font = ProofReadPicture._load_font()
        assert font is not None

    def test_falls_back_to_default_when_truetype_unavailable(self):
        with mock.patch(
            "service.ws_re.register.statistic.picture.ImageFont.truetype",
            side_effect=OSError,
        ):
            font = ProofReadPicture._load_font()
        compare(True, isinstance(font, (ImageFont.ImageFont, ImageFont.FreeTypeFont)))


class TestCreatePicture(BaseTestRegister):
    def setUp(self):
        copy_tst_data("I_1_alpha", "I_1")

    def test_creates_png_with_expected_dimensions(self):
        volume = Volume(name="I,1", year=1893, data_item="Q1", start_column="1", end_column="10")
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create(out_path)
                compare(True, out_path.exists())
                with Image.open(out_path) as image:
                    compare("PNG", image.format)
                    compare((LABEL_WIDTH + 10, HEADER_HEIGHT + LINE_HEIGHT), image.size)

    def _create_volume(self, end_column: str, volume_name: str = "I,1", start_column: str = "1") -> Image.Image:
        volume = Volume(name="I,1", year=1893, data_item="Q1", start_column=start_column, end_column=end_column)
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create_volume(volume_name, out_path)
                with Image.open(out_path) as image:
                    image.load()
                    return image

    def test_volume_is_broken_into_lines(self):
        # lines 1-50, 51-100 and 101-120. The picture is too small to widen the columns, they stay one pixel wide.
        image = self._create_volume("120")
        compare((LABEL_WIDTH + 50, 3 * (HEADER_HEIGHT + LINE_HEIGHT)), image.size)
        # the first line is complete, there is no gridline gap before column 50
        compare(COLOR_BLACK, image.getpixel((LABEL_WIDTH + 49, HEADER_HEIGHT)))

    def test_volume_lines_start_at_full_fifties(self):
        # columns 23-120: the first line starts at 0, its first 23 columns are blank (white)
        image = self._create_volume("120", start_column="23")
        compare((LABEL_WIDTH + 50, 3 * (HEADER_HEIGHT + LINE_HEIGHT)), image.size)
        compare(COLOR_WHITE, image.getpixel((LABEL_WIDTH + 22, HEADER_HEIGHT)))
        compare(COLOR_BLACK, image.getpixel((LABEL_WIDTH + 23, HEADER_HEIGHT)))

    def test_volume_columns_are_widened_to_the_ratio(self):
        # 26 lines, columns 1-1299 (line 1 starts at 0). The columns are 11 pixels wide to get the ratio of the picture of all volumes.
        image = self._create_volume("1299")
        compare((LABEL_WIDTH + 50 * 11, 26 * (HEADER_HEIGHT + LINE_HEIGHT)), image.size)
        compare(0.87, round(image.size[0] / image.size[1], 2))

    def test_unknown_volume_raises(self):
        with self.assertRaisesRegex(ValueError, "There is no register of II,1"):
            self._create_volume("120", "II,1")

    def test_volume_without_columns_raises(self):
        volume = Volume(name="R", year=1980, data_item="Q9")
        copy_tst_data("I_1_alpha", volume.file_name)
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume]
            with (
                tempfile.TemporaryDirectory() as tmp_dir,
                self.assertRaisesRegex(ValueError, "The columns of R are unknown"),
            ):
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create_volume(
                    "R", Path(tmp_dir).joinpath("out.png")
                )

    def test_skips_volumes_without_columns(self):
        # The volume without columns is skipped; only I,1 contributes a row.
        volume_with_columns = Volume(name="I,1", year=1893, data_item="Q1", start_column="1", end_column="5")
        volume_no_columns = Volume(name="R", year=1980, data_item="Q9")
        # the register of the volume exists, otherwise it would be skipped before
        copy_tst_data("I_1_alpha", volume_no_columns.file_name)
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume_with_columns, volume_no_columns]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create(out_path)
                with Image.open(out_path) as image:
                    compare((LABEL_WIDTH + 5, HEADER_HEIGHT + LINE_HEIGHT), image.size)

    def test_skips_volumes_without_json_file(self):
        present = Volume(name="I,1", year=1893, data_item="Q1", start_column="1", end_column="5")
        missing = Volume(name="II,1", year=1896, data_item="Q2", start_column="1", end_column="5")
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [present, missing]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create(out_path)
                with Image.open(out_path) as image:
                    # Only one row (the present volume) is rendered.
                    compare(HEADER_HEIGHT + LINE_HEIGHT, image.size[1])

    def test_renders_label_and_bar_pixels(self):
        volume = Volume(name="I,1", year=1893, data_item="Q1", start_column="1", end_column="6")
        # Single PD lemma with proof_read=3 → green bar across the entire volume span.
        lemmas = [
            {
                "lemma": "Solo",
                "history": {"3": "200101"},
                "no_creative_height": True,
                "chapters": [{"start": 1, "end": 6, "author": "Abert"}],
            }
        ]
        json_file = Path(__file__).parent.parent.joinpath("mock_data", "I_1.json")
        with open(json_file, "w", encoding="utf-8") as fp:
            json.dump(lemmas, fp)
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create(out_path)
                with Image.open(out_path) as image:
                    pixels = image.load()
                    # Bar pixels are green inside the span.
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH, HEADER_HEIGHT])
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 5, HEADER_HEIGHT])

    def test_gridline_does_not_overwrite_marked_column_data(self):
        # Col 50 is the first marked column. Give it its own (yellow) lemma so
        # we can prove the gridline gap doesn't replace its data.
        volume = Volume(name="I,1", year=1893, data_item="Q1", start_column="1", end_column="55")
        lemmas = [
            {
                "lemma": "Before",
                "history": {"3": "200101"},
                "no_creative_height": True,
                "chapters": [{"start": 1, "end": 49, "author": "Abert"}],
            },
            {
                "lemma": "Marked",
                "history": {"2": "200101"},
                "no_creative_height": True,
                "chapters": [{"start": 50, "end": 50, "author": "Abert"}],
            },
            {
                "lemma": "After",
                "history": {"3": "200101"},
                "no_creative_height": True,
                "chapters": [{"start": 51, "end": 55, "author": "Abert"}],
            },
        ]
        json_file = Path(__file__).parent.parent.joinpath("mock_data", "I_1.json")
        with open(json_file, "w", encoding="utf-8") as fp:
            json.dump(lemmas, fp)
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create(out_path)
                with Image.open(out_path) as image:
                    pixels = image.load()
                    bar_y = HEADER_HEIGHT + 1
                    # Col 49 (offset 48) green, gridline gap (offset 49) white,
                    # col 50 (offset 50) yellow — preserved! — col 51 (offset 51) green.
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 48, bar_y])
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 49, bar_y])
                    compare(COLOR_KORRIGIERT, pixels[LABEL_WIDTH + 50, bar_y])
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 51, bar_y])

    def test_each_row_has_its_own_header_and_gridline(self):
        # Two volumes with different start columns. Each row gets its own header
        # placed directly above its bar, and gridlines align with that volume's
        # actual column numbers.
        volume_a = Volume(name="I,1", year=1893, data_item="Q1", start_column="1", end_column="250")
        volume_b = Volume(name="I,2", year=1894, data_item="Q2", start_column="1439", end_column="1700")
        lemmas_a = [
            {
                "lemma": "A",
                "history": {"3": "200101"},
                "no_creative_height": True,
                "chapters": [{"start": 1, "end": 250, "author": "Abert"}],
            }
        ]
        lemmas_b = [
            {
                "lemma": "B",
                "history": {"3": "200101"},
                "no_creative_height": True,
                "chapters": [{"start": 1439, "end": 1700, "author": "Abert"}],
            }
        ]
        mock_dir = Path(__file__).parent.parent.joinpath("mock_data")
        with open(mock_dir.joinpath("I_1.json"), "w", encoding="utf-8") as fp:
            json.dump(lemmas_a, fp)
        with open(mock_dir.joinpath("I_2.json"), "w", encoding="utf-8") as fp:
            json.dump(lemmas_b, fp)
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume_a, volume_b]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create(out_path)
                with Image.open(out_path) as image:
                    pixels = image.load()
                    row_block = HEADER_HEIGHT + LINE_HEIGHT
                    bar_a_y = HEADER_HEIGHT + 1
                    bar_b_y = row_block + HEADER_HEIGHT + 1
                    # The gridline gap is inserted *before* each marked column
                    # so the column's data is not overwritten.
                    # Volume I,1 (start=1): gridline gaps before cols 50, 100, 150
                    # → offsets 49, 100, 151. Each marked column's data sits one
                    # pixel after its gap (col 50 at 50, col 100 at 101, …).
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 49, bar_a_y])
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 100, bar_a_y])
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 151, bar_a_y])
                    # Marked-column data is preserved (no overlap).
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 50, bar_a_y])
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 101, bar_a_y])
                    # Volume I,2 (start=1439): first marked column is 1450, at
                    # col_idx 11. Gap goes before it → offset 11. Next marked
                    # column 1500 sits 50 cols later, with one gap already
                    # inserted, so its gap is at offset 62.
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 11, bar_b_y])
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 62, bar_b_y])
                    # Col 1450 data preserved at offset 12, col 1500 at offset 63.
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 12, bar_b_y])
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 63, bar_b_y])

    def test_draws_white_gridline_every_50_columns(self):
        # Bar wide enough to contain several gridlines (at columns 50, 100, …).
        volume = Volume(name="I,1", year=1893, data_item="Q1", start_column="1", end_column="250")
        # Single green span covering the full bar — gridline pixels must overwrite it.
        lemmas = [
            {
                "lemma": "Solo",
                "history": {"3": "200101"},
                "no_creative_height": True,
                "chapters": [{"start": 1, "end": 250, "author": "Abert"}],
            }
        ]
        json_file = Path(__file__).parent.parent.joinpath("mock_data", "I_1.json")
        with open(json_file, "w", encoding="utf-8") as fp:
            json.dump(lemmas, fp)
        with mock.patch("service.ws_re.register.registers.Volumes") as volumes_mock:
            volumes_mock.return_value.all_volumes = [volume]
            with tempfile.TemporaryDirectory() as tmp_dir:
                out_path = Path(tmp_dir).joinpath("out.png")
                ProofReadPicture(mock.Mock(), mock.Mock(), Registers()).create(out_path)
                with Image.open(out_path) as image:
                    pixels = image.load()
                    bar_y = HEADER_HEIGHT + 1
                    # Gridline gaps before cols 50, 100, 150 → offsets 49, 100, 151.
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 49, bar_y])
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 100, bar_y])
                    compare(COLOR_WHITE, pixels[LABEL_WIDTH + 151, bar_y])
                    # Marked column data is preserved on the right side of the
                    # gap (col 50 at offset 50, col 100 at offset 101).
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 48, bar_y])
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 50, bar_y])
                    compare(COLOR_FERTIG, pixels[LABEL_WIDTH + 101, bar_y])
