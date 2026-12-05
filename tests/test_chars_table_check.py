"""Offline tests. Every grid is made up; no Census file is used."""
import io
import json
import os
import sys
import types
import unittest
from typing import Dict, List, Optional
from unittest import mock

from chars_table_check import reader
from chars_table_check.cli import main, run
from chars_table_check.model import Sheet

REGIONS = ["United States", "Northeast", "Midwest", "South", "West"]
HEAD = [
    ["Made-up houses completed by kind", "", "", "", "", "", ""],
    ["(Invented numbers for a test)", "", "", "", "", "", ""],
    ["", "", "", "", "", "", ""],
    ["Year", "Number of houses", "", "", "Percent distribution", "", ""],
    ["", "Total", "Alpha", "Beta", "Total", "Alpha", "Beta"],
]
REGION_ROW = [100.0, 60.0, 40.0, 100.0, 60.0, 40.0]
US_ROW = [400.0, 240.0, 160.0, 100.0, 60.0, 40.0]


def five(years=(2021, 2022, 2023), panels=1,
         edit: Optional[Dict[tuple, list]] = None) -> List[list]:
    """A clean five-region sheet; edit maps (region, year) to a new row."""
    edit = edit or {}
    rows = [list(r) for r in HEAD]
    for _ in range(panels):
        for region in REGIONS:
            rows.append(["", region, "", "", "", "", ""])
            for year in years:
                base = US_ROW if region == "United States" else REGION_ROW
                rows.append([float(year)] + list(edit.get((region, year), base)))
    return rows


def us_only(values: List[list], first_year: int = 1901, pad: int = 0) -> List[list]:
    """A United States block; pad adds clean rows so one bad row stays a row."""
    rows = [list(r) for r in HEAD] + [["", "United States", "", "", "", "", ""]]
    for n, row in enumerate(list(values) + [REGION_ROW] * pad):
        rows.append([float(first_year + n)] + list(row))
    return rows


def lines(sheets: List[Sheet]) -> List[str]:
    return [f.line() for f in run(sheets)["findings"]]  # type: ignore[union-attr]


def cli(argv: List[str], data: bytes = b"", read_xls=None):
    out, err = io.StringIO(), io.StringIO()

    def opener(path: str) -> bytes:
        if path == "missing.json":
            raise OSError("missing")
        return data

    code = main(argv, out, err, opener, read_xls)
    return code, out.getvalue(), err.getvalue()


class LayoutTests(unittest.TestCase):
    def test_clean_sheet_has_no_findings(self) -> None:
        report = run([Sheet("w.xls", "S", five())])
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["rows"], {"testable": 15, "skipped": 0,
                                          "region_tested": 3})
        self.assertEqual(report["result"], {"error": 0, "warning": 0, "info": 0})

    def test_repeated_year_is_year_dup(self) -> None:
        rows = five()
        rows.insert(20, [2023.0] + REGION_ROW)
        self.assertEqual(lines([Sheet("w.xls", "S", rows)]), [
            "w.xls S South 2023 year-dup error: year 2023 appears 2 times in this "
            "block (rows 21 and 22)"])

    def test_region_years_warning(self) -> None:
        rows = five()
        rows.insert(10, [2020.0] + REGION_ROW)
        self.assertEqual(lines([Sheet("w.xls", "S", rows)]), [
            "w.xls S Northeast 2020 region-years warning: year 2020 is in Northeast "
            "but not in United States, Midwest, South, West"])

    def test_us_longer_info(self) -> None:
        rows = five()
        rows[6:6] = [[2019.0] + US_ROW, [2020.0] + US_ROW]
        self.assertEqual(lines([Sheet("w.xls", "S", rows)]), [
            "w.xls S United_States - us-longer info: United States starts in 2019, "
            "the four regions start in 2021"])
        later = five()
        later.insert(9, [2024.0] + US_ROW)
        self.assertEqual(lines([Sheet("w.xls", "S", later)]), [
            "w.xls S United_States 2024 region-years warning: year 2024 is in United "
            "States but not in Northeast, Midwest, South, West"])

    def test_no_percent_sheet(self) -> None:
        rows = [["Made-up medians", "", ""], ["Year", "Median", "Mean"],
                ["", "United States", ""], [2021.0, 7.0, "(NA)"], [2022.0, 99.0, "x"]]
        self.assertEqual(lines([Sheet("m.xls", "Med", rows)]), [
            "m.xls Med - - no-percent info: no Percent distribution cell in rows 1 "
            "to 8; only the layout is checked"])

    def test_shapes_and_panels(self) -> None:
        panels = five(panels=2)
        panels.insert(38, [2021.0] + REGION_ROW)
        none = [list(r) for r in HEAD] + [[2021.0] + US_ROW, [2021.0] + US_ROW]
        spaced = five()
        spaced[5][0], spaced[17][1] = " ", " South "
        sheets = [Sheet("a.xls", "Five", spaced), Sheet("a.xls", "Two", panels),
                  Sheet("a.xls", "Four", five(panels=4)),
                  Sheet("b.xls", "Us", us_only([US_ROW])),
                  Sheet("b.xls", "None", none), Sheet("c.xls", "Many", five(panels=5))]
        report = run(sheets)
        self.assertEqual(report["shapes"], {"five-regions": 1, "repeated-panels": 2,
                                            "us-only": 1, "no-regions": 1, "other": 1})
        self.assertEqual((report["workbooks"], report["sheets"]), (3, 6))
        self.assertEqual([f.line() for f in report["findings"]], [  # type: ignore
            "a.xls Two South/2 2021 year-dup error: year 2021 appears 2 times in "
            "this block (rows 39 and 40)",
            "c.xls Many - - layout error: region rows are not five-regions, "
            "repeated-panels, us-only or no-regions"])

    def test_layout_errors(self) -> None:
        def one(rows: List[list]) -> List[str]:
            return lines([Sheet("w.xls", "L", rows)])

        no_title = five()
        no_title[0][0] = ""
        two_percent = five()
        two_percent[3][6] = "Percent distribution"
        narrow = five()
        narrow[3][4], narrow[3][2] = "", "Percent distribution"
        other = five()
        other[5][1] = "Midwest"
        bad_year = five()
        bad_year[6][0] = 2021.5
        early = five()
        early.insert(5, [2020.0] + US_ROW)
        bad_cell = five()
        bad_cell[7][2] = "x"
        short = five()
        short[7] = short[7][:6]
        extra = five()
        extra[7] = extra[7] + ["note"]
        typed = five()
        typed[7][3] = "#cell-type-3"
        huge = five()
        huge[7][2] = -1e15
        self.assertEqual(one(no_title), ["w.xls L - - layout error: A1 holds no title"])
        self.assertEqual(one(two_percent), [
            "w.xls L - - layout error: more than one Percent distribution cell in "
            "rows 1 to 8"])
        self.assertEqual(one(narrow), [
            "w.xls L - - layout error: Percent distribution in column C leaves no "
            "category column"])
        self.assertEqual(one(other), [
            "w.xls L - - layout error: region rows are not five-regions, "
            "repeated-panels, us-only or no-regions"])
        self.assertEqual(one([list(r) for r in HEAD]), [
            "w.xls L - - layout error: no year row"])
        self.assertEqual(one(bad_year), [
            "w.xls L United_States - layout error: row 7: column A holds 2021.5, not "
            "a year from 1900 to 2100",
            "w.xls L Northeast 2021 region-years warning: year 2021 is in Northeast, "
            "Midwest, South, West but not in United States"])
        self.assertEqual(one(early), [
            "w.xls L - 2020 layout error: row 6: year row before the first region "
            "row"])
        self.assertEqual(one(bad_cell), [
            "w.xls L United_States 2022 layout error: cell C8 is not a number, (Z), "
            "(NA) or (S)"])
        self.assertEqual(one(short), [
            "w.xls L United_States 2022 layout error: row 8 is shorter than the "
            "count and percent blocks"])
        self.assertEqual(one(extra), [
            "w.xls L United_States 2022 layout error: cell H8 is outside the count "
            "and percent blocks"])
        self.assertEqual(one(typed), [
            "w.xls L United_States 2022 layout error: cell D8 is not a number, (Z), "
            "(NA) or (S)"])
        self.assertEqual(one(huge), [
            "w.xls L United_States 2022 layout error: cell C8 is 1e15 or more in "
            "size"])


    def test_year_bounds(self) -> None:
        rows = us_only([REGION_ROW] * 2, 1899) + us_only([REGION_ROW] * 2, 2100)[6:]
        self.assertEqual(lines([Sheet("w.xls", "Y", rows)]), [
            "w.xls Y United_States - layout error: row 7: column A holds 1899, not a "
            "year from 1900 to 2100",
            "w.xls Y United_States - layout error: row 10: column A holds 2101, not "
            "a year from 1900 to 2100"])

    def test_percent_cell_in_rows_1_to_8(self) -> None:
        blank = ["", "", "", "", "", "", ""]
        row8 = five()
        row8[3:3] = [list(blank) for _ in range(4)]
        self.assertEqual(lines([Sheet("w.xls", "P", row8)]), [])
        row9 = five()
        row9[3:3] = [list(blank) for _ in range(5)]
        self.assertEqual(lines([Sheet("w.xls", "P", row9)]), [
            "w.xls P - - no-percent info: no Percent distribution cell in rows 1 to "
            "8; only the layout is checked"])
        title = five()
        title[0][0], title[3][4] = "Percent distribution of made-up houses", ""
        self.assertEqual(lines([Sheet("w.xls", "P", title)]), [
            "w.xls P - - no-percent info: no Percent distribution cell in rows 1 to "
            "8; only the layout is checked"])


class ArithmeticTests(unittest.TestCase):
    def test_total_raised_by_5(self) -> None:
        rows = us_only([[105.0, 60.0, 40.0, 100.0, 60.0, 40.0]], 2001, pad=40)
        self.assertEqual(lines([Sheet("w.xls", "T", rows)]), [
            "w.xls T United_States 2001 total error: categories C to D add to 100 "
            "but the total is 105 (allowed 2)",
            "w.xls T United_States 2001 percent-count error: percent F is 60 but "
            "100 x 60 / 105 = 57.1 (allowed 1.5)",
            "w.xls T United_States 2001 percent-count error: percent G is 40 but "
            "100 x 40 / 105 = 38.1 (allowed 1.5)"])

    def test_percent_total(self) -> None:
        rows = us_only([[100.0, 60.0, 40.0, 100.0, 61.4, 40.0]], 2001, pad=40)
        self.assertEqual(lines([Sheet("w.xls", "P", rows)]), [
            "w.xls P United_States 2001 percent-total error: percents F to G add to "
            "101.4 but the percent total is 100 (allowed 1)"])

    def test_percent_count_4_points(self) -> None:
        rows = us_only([[100.0, 60.0, 40.0, 100.0, 64.0, 36.0]], 2001, pad=40)
        self.assertEqual(lines([Sheet("w.xls", "C", rows)]), [
            "w.xls C United_States 2001 percent-count error: percent F is 64 but "
            "100 x 60 / 100 = 60.0 (allowed 1.5)",
            "w.xls C United_States 2001 percent-count error: percent G is 36 but "
            "100 x 40 / 100 = 40.0 (allowed 1.5)"])

    def test_small_total_skips_percent_count(self) -> None:
        rows = us_only([[49.0, 20.0, 29.0, 100.0, 50.0, 50.0],
                        [50.0, 30.0, 20.0, 100.0, 63.0, 37.0]], 2001, pad=40)
        self.assertEqual(lines([Sheet("w.xls", "C", rows)]), [
            "w.xls C United_States 2002 percent-count error: percent F is 63 but "
            "100 x 30 / 50 = 60.0 (allowed 2.0)",
            "w.xls C United_States 2002 percent-count error: percent G is 37 but "
            "100 x 20 / 50 = 40.0 (allowed 2.0)"])

    def test_one_category_has_no_percent_total(self) -> None:
        rows = [["Made-up one category", "", "", "", ""],
                ["Year", "Number", "", "Percent distribution", ""],
                ["", "United States", "", "", ""], [2021.0, 100.0, 100.0, 103.0, 100.0]]
        self.assertEqual(lines([Sheet("w.xls", "K1", rows)]), [])

    def test_z_cells(self) -> None:
        rows = us_only([[100.0, 97.0, "(Z)", 100.0, 97.0, "(Z)"],
                        [100.0, 97.5, "(Z)", 100.0, 98.5, "(Z)"],
                        [100.0, 100.0, "(Z)", 100.0, 98.5, 2.0],
                        [100.0, 99.0, "(Z)", 100.0, 97.9, 2.1],
                        [100.0, 99.0, 1.0, 100.0, 98.6, "(Z)"]], 2001, pad=40)
        self.assertEqual(lines([Sheet("w.xls", "Z", rows)]), [
            "w.xls Z United_States 2001 total error: categories C to D add to 97 but "
            "the total is 100 (allowed 2.5)",
            "w.xls Z United_States 2001 percent-total error: percents F to G add to "
            "97 but the percent total is 100 (allowed 1.5)",
            "w.xls Z United_States 2004 percent-count error: percent G is 2.1 but "
            "100 x 0 / 100 = 0.0 (allowed 2.0)"])

    def test_region_sum_raised_by_6(self) -> None:
        rows = five(edit={
            ("United States", 2022): [406.0, 246.0, 160.0, 100.0, 60.0, 40.0],
            ("United States", 2023): [394.0, 234.0, 160.0, 100.0, 59.4, 40.6]})
        report = run([Sheet("w.xls", "R", rows)])
        self.assertEqual([f.line() for f in report["findings"]], [  # type: ignore
            "w.xls R United_States 2022 region-sum error: column B: United States "
            "406 but the four regions add to 400 (allowed 2)",
            "w.xls R United_States 2022 region-sum error: column C: United States "
            "246 but the four regions add to 240 (allowed 2)",
            "w.xls R United_States 2023 region-sum error: column B: United States "
            "394 but the four regions add to 400 (allowed 2)",
            "w.xls R United_States 2023 region-sum error: column C: United States "
            "234 but the four regions add to 240 (allowed 2)"])
        self.assertEqual(report["rows"]["region_tested"], 3)  # type: ignore[index]

    def test_region_sum_z_tolerance(self) -> None:
        rows = five(edit={
            ("West", 2022): [100.0, 100.0, "(Z)", 100.0, 100.0, "(Z)"],
            ("United States", 2022): [402.5, 282.5, 120.0, 100.0, 70.2, 29.8]})
        self.assertEqual(lines([Sheet("w.xls", "R", rows)]), [])

    def test_na_and_s_rows_are_skipped(self) -> None:
        report = run([Sheet("w.xls", "N", five(edit={
            ("South", 2022): [999.0, 1.0, "(NA)", 100.0, 1.0, 1.0],
            ("West", 2023): [999.0, 1.0, 1.0, "(S)", 1.0, 1.0]}))])
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["rows"], {"testable": 13, "skipped": 2,
                                          "region_tested": 1})

    def test_nonadditive_sheet(self) -> None:
        bad = [100.0, 70.0, 40.0, 100.0, 70.0, 40.0]
        for failing in (6, 5):
            rows = us_only([bad] * failing + [REGION_ROW] * (100 - failing))
            self.assertEqual(lines([Sheet("w.xls", "N", rows)]), [
                f"w.xls N - - nonadditive info: of 100 testable rows, total fails on "
                f"{failing}, percent-total on {failing} and percent-count on 0; 5 "
                f"percent or more, so no row errors"])
        rows = us_only([bad] * 1 + [REGION_ROW] * 18)
        found = run([Sheet("w.xls", "N", rows)])["findings"]
        self.assertEqual([f.check for f in found],  # type: ignore[union-attr]
                         ["total", "percent-total"])
        rows = us_only([bad] * 4 + [REGION_ROW] * 96)
        found = run([Sheet("w.xls", "N", rows)])["findings"]
        self.assertEqual([(f.year, f.check) for f in found], [  # type: ignore
            (str(y), c) for y in range(1901, 1905) for c in ("total", "percent-total")])


GRID = json.dumps([{"workbook": "g.xls", "sheet": "G", "rows": five(
    edit={("West", 2021): [100, 61, 40, 100, 60, 40]})}]).encode()


class InputTests(unittest.TestCase):
    def test_grid_json_cli(self) -> None:
        code, out, err = cli(["--grid-json", "g.json"], GRID)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, (
            "sheets workbooks=1 sheets=1 five-regions=1 repeated-panels=0 us-only=0 "
            "no-regions=0 other=0\n"
            "rows testable=15 skipped=0 nonadditive-sheets=0 region-years-tested=3\n"
            "result errors=0 warnings=0 infos=0\n"))
        bad = json.dumps([{"workbook": "g.xls", "sheet": "G", "rows": five(
            edit={("West", 2021): [100, 66, 40, 100, 60, 40]})}]).encode()
        code, out, err = cli(["--grid-json", "g.json"], bad)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out.splitlines()[:3], [
            "g.xls G West 2021 total error: categories C to D add to 106 but the "
            "total is 100 (allowed 2)",
            "g.xls G West 2021 percent-count error: percent F is 60 but 100 x 66 / "
            "100 = 66.0 (allowed 1.5)",
            "g.xls G United_States 2021 region-sum error: column C: United States "
            "240 but the four regions add to 246 (allowed 2)"])

    def test_warning_alone_exits_0(self) -> None:
        rows = five()
        rows.insert(10, [2020.0] + REGION_ROW)
        data = json.dumps([{"workbook": "g.xls", "sheet": "G", "rows": rows}]).encode()
        code, out, _ = cli(["--grid-json", "g.json"], data)
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("result errors=0 warnings=1 infos=0\n"))

    def test_grid_json_errors(self) -> None:
        item = {"workbook": "g.xls", "sheet": "G", "rows": [["t"]]}
        cases = [
            (b"\xff[]", "the grid JSON is not valid UTF-8 JSON"),
            (b"[", "the grid JSON is not valid UTF-8 JSON"),
            (b'[{"workbook": "g", "sheet": "G", "rows": [[NaN]]}]',
             "the grid JSON is not valid UTF-8 JSON"),
            (b"[" * 100000, "the grid JSON is not valid UTF-8 JSON"),
            (b"{}", "the grid JSON is not a non-empty list"),
            (b"[]", "the grid JSON is not a non-empty list"),
            (json.dumps([[1]]).encode(), "grid item 1 is not an object with exactly "
             "workbook, sheet and rows"),
            (json.dumps([dict(item, extra=1)]).encode(), "grid item 1 is not an "
             "object with exactly workbook, sheet and rows"),
            (json.dumps([dict(item, sheet=" ")]).encode(),
             "grid item 1 needs a non-empty workbook and sheet"),
            (json.dumps([item, dict(item, rows=[1])]).encode(),
             "grid item 2 rows is not a list of lists"),
            (json.dumps([dict(item, rows=[[True]])]).encode(),
             "grid item 1 has a cell that is not a finite number or a text"),
            (json.dumps([dict(item, rows=[[None]])]).encode(),
             "grid item 1 has a cell that is not a finite number or a text"),
            (b'[{"workbook": "g\\ud800", "sheet": "G", "rows": [["t"]]}]',
             "grid item 1 needs a non-empty workbook and sheet"),
            (b'[{"workbook": "g", "sheet": "G", "rows": [["\\udc80"]]}]',
             "grid item 1 has a cell that is not a finite number or a text"),
            (b'[{"workbook": "g", "sheet": "G", "rows": [[1e999]]}]',
             "grid item 1 has a cell that is not a finite number or a text"),
            (b'[{"workbook": "g", "sheet": "G", "rows": [[' + b"9" * 5000 + b"]]}]",
             "grid item 1 has a cell that is not a finite number or a text"),
        ]
        for data, message in cases:
            code, out, err = cli(["--grid-json", "g.json"], data)
            self.assertEqual((code, out, err),
                             (2, "", f"chars-table-check: {message}\n"), data[:40])
        code, out, err = cli(["--grid-json", "missing.json"])
        self.assertEqual((code, out, err), (
            2, "", "chars-table-check: missing.json: cannot read the file\n"))

    def test_names_are_printed_safely(self) -> None:
        rows = five()
        rows.insert(20, [2023.0] + REGION_ROW)
        data = json.dumps([{"workbook": "my book.xls", "sheet": "a\nb\tc\u00a0d",
                            "rows": rows}]).encode()
        code, out, _ = cli(["--grid-json", "g.json"], data)
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines()[0],
                         "my_book.xls a_b_c_d South 2023 year-dup error: year 2023 "
                         "appears 2 times in this block (rows 21 and 22)")

    def test_bom_and_integer_cells(self) -> None:
        code, out, _ = cli(["--grid-json", "g.json"], b"\xef\xbb\xbf" + GRID)
        self.assertEqual(code, 0)
        self.assertIn("result errors=0 warnings=0 infos=0", out)


class CliTests(unittest.TestCase):
    def test_usage_errors(self) -> None:
        usage = ("chars-table-check: usage: python3 -B -m chars_table_check [--json] "
                 "(PATH... | --grid-json FILE)\n")
        for argv in ([], ["--json"], ["--grid-json"], ["--grid-json", "a", "b.xls"],
                     ["-x", "a.xls"], ["--json", "--json", "a.xls"],
                     ["--grid-json", "a", "--grid-json", "b"]):
            self.assertEqual(cli(argv), (2, "", usage), argv)

    def test_paths(self) -> None:
        here = os.path.dirname(os.path.abspath(__file__))
        self.assertEqual(cli(["no-such.xls"]), (
            2, "", "chars-table-check: no-such.xls: no such file or directory\n"))
        self.assertEqual(cli([here]), (
            2, "", f"chars-table-check: {here}: no .xls file in this directory\n"))
        seen: List[str] = []

        def fake(path: str) -> List[Sheet]:
            seen.append(path)
            return [Sheet("f.xls", "F", five())]

        code, out, err = cli([__file__], read_xls=fake)
        self.assertEqual((code, err, seen), (0, "", [__file__]))
        self.assertTrue(out.endswith("result errors=0 warnings=0 infos=0\n"))

    def test_missing_xlrd(self) -> None:
        with mock.patch.dict(sys.modules, {"xlrd": None}):
            code, out, err = cli([__file__])
        self.assertEqual((code, out, err), (
            2, "", "chars-table-check: reading .xls files needs xlrd 2.0.2 "
            "(pip install xlrd==2.0.2)\n"))

    def test_json_output(self) -> None:
        rows = five()
        rows.insert(20, [2023.0] + REGION_ROW)
        data = json.dumps([{"workbook": "g.xls", "sheet": "G", "rows": rows}]).encode()
        code, out, err = cli(["--json", "--grid-json", "g.json"], data)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(json.loads(out), {
            "findings": [{"workbook": "g.xls", "sheet": "G", "region": "South",
                          "year": "2023", "check": "year-dup", "severity": "error",
                          "message": "year 2023 appears 2 times in this block (rows "
                                     "21 and 22)"}],
            "workbooks": 1, "sheets": 1, "nonadditive": 0,
            "shapes": {"five-regions": 1, "repeated-panels": 0, "us-only": 0,
                       "no-regions": 0, "other": 0},
            "rows": {"testable": 16, "skipped": 0, "region_tested": 2},
            "result": {"error": 1, "warning": 0, "info": 0}})


class FakeCell:
    def __init__(self, ctype: int, value: object) -> None:
        self.ctype, self.value = ctype, value


class FakeSheet:
    name = "Fake"
    nrows, ncols = 1, 5

    def cell(self, r: int, c: int) -> FakeCell:
        return [FakeCell(1, "Title"), FakeCell(2, 7), FakeCell(0, ""),
                FakeCell(6, ""), FakeCell(3, 45000.0)][c]


def fake_xlrd(fail: bool) -> types.ModuleType:
    module = types.ModuleType("xlrd")

    def open_workbook(path: str, logfile: object) -> object:
        if fail:
            raise ValueError("damaged")
        return types.SimpleNamespace(sheets=lambda: [FakeSheet()])

    module.open_workbook = open_workbook  # type: ignore[attr-defined]
    module.XL_CELL_EMPTY, module.XL_CELL_TEXT, module.XL_CELL_NUMBER = 0, 1, 2  # type: ignore[attr-defined]
    module.XL_CELL_BLANK = 6  # type: ignore[attr-defined]
    return module


class ReaderTests(unittest.TestCase):
    def test_reader_turns_cells_into_a_grid(self) -> None:
        with mock.patch.dict(sys.modules, {"xlrd": fake_xlrd(False)}):
            sheets = reader.read_xls(os.path.join("dir", "book.xls"))
        self.assertEqual(sheets, [Sheet("book.xls", "Fake",
                                        [["Title", 7.0, "", "", "#cell-type-3"]])])
        self.assertIsInstance(sheets[0].rows[0][1], float)

    def test_unreadable_xls(self) -> None:
        with mock.patch.dict(sys.modules, {"xlrd": fake_xlrd(True)}):
            code, out, err = cli([__file__])
        name = os.path.basename(__file__)
        self.assertEqual((code, out, err), (
            2, "", f"chars-table-check: {name}: not a readable .xls file\n"))


if __name__ == "__main__":
    unittest.main()
