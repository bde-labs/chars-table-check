"""Checks 2 to 4: category and percent totals, percent against count, regions."""
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Dict, List, Tuple

from .layout import REGIONS, Layout, YearRow, col_name, region_token
from .model import Cell, Finding, Sheet

IDENTITIES = ("total", "percent-total", "percent-count")
MIN_ROWS = 20  # a sheet needs this many testable rows to be called nonadditive


@dataclass
class Tally:
    testable: int = 0
    skipped: int = 0
    region_tested: int = 0
    nonadditive: bool = False
    findings: List[Finding] = field(default_factory=list)


def value(cell: Cell) -> Fraction:
    """A number exactly as stored; (Z) is 0."""
    return Fraction(0) if cell == "(Z)" else Fraction(cell)


def show(number: Fraction) -> str:
    if number.denominator == 1:
        return str(number.numerator)
    return f"{float(number):.10g}"


def show1(number: Fraction) -> str:
    return f"{float(number):.1f}"


def ceil_half(n: int) -> int:
    return (n + 1) // 2


def testable(row: YearRow, width: int) -> bool:
    return row.usable and not any(c in ("(NA)", "(S)") for c in row.cells[1:width])


def _row_failures(row: YearRow, p: int) -> List[Tuple[str, str]]:
    counts = row.cells[1:p]
    percents = row.cells[p:2 * p - 1]
    k = p - 2
    out: List[Tuple[str, str]] = []
    z = sum(c == "(Z)" for c in counts)
    total = value(counts[0])
    parts = sum((value(c) for c in counts[1:]), Fraction(0))
    allowed = ceil_half(k + 1) + Fraction(z, 2)
    if abs(parts - total) > allowed:
        out.append(("total", f"categories {col_name(2)} to {col_name(p - 1)} add to "
                    f"{show(parts)} but the total is {show(total)} "
                    f"(allowed {show(allowed)})"))
    if k >= 2:
        zp = sum(c == "(Z)" for c in percents)
        ptotal = value(percents[0])
        pparts = sum((value(c) for c in percents[1:]), Fraction(0))
        allowed = ceil_half(k) + Fraction(zp, 2)
        if abs(pparts - ptotal) > allowed:
            out.append(("percent-total", f"percents {col_name(p + 1)} to "
                        f"{col_name(2 * p - 2)} add to {show(pparts)} but the percent "
                        f"total is {show(ptotal)} (allowed {show(allowed)})"))
    if total >= 50:
        for j in range(1, k + 1):
            expected = 100 * value(counts[j]) / total
            allowed = 1 + Fraction(50) / total
            if counts[j] == "(Z)":
                allowed += Fraction(50) / total
            published = value(percents[j])
            if abs(published - expected) > allowed:
                out.append(("percent-count", f"percent {col_name(p + j)} is "
                            f"{show(published)} but 100 x {show(value(counts[j]))} / "
                            f"{show(total)} = {show1(expected)} "
                            f"(allowed {show1(allowed)})"))
    return out


def check_sheet(sheet: Sheet, layout: Layout) -> Tally:
    tally = Tally()
    p = layout.percent_col
    if p is None or not layout.usable:
        return tally
    width = 2 * p - 1
    failures: List[Tuple[YearRow, List[Tuple[str, str]]]] = []
    for row in layout.rows:
        if not row.usable:
            continue
        if not testable(row, width):
            tally.skipped += 1
            continue
        tally.testable += 1
        failures.append((row, _row_failures(row, p)))
    failing = {name: sum(any(f[0] == name for f in fs) for _, fs in failures)
               for name in IDENTITIES}
    if tally.testable >= MIN_ROWS and any(20 * n >= tally.testable
                                          for n in failing.values()):
        tally.nonadditive = True
        tally.findings.append(Finding(
            sheet.workbook, sheet.sheet, "-", "-", "nonadditive", "info",
            f"of {tally.testable} testable rows, total fails on {failing['total']}, "
            f"percent-total on {failing['percent-total']} and percent-count on "
            f"{failing['percent-count']}; 5 percent or more, so no row errors"))
        return tally
    for row, fs in failures:
        for check, message in fs:
            tally.findings.append(Finding(sheet.workbook, sheet.sheet,
                                          region_token(row.region, row.panel),
                                          str(row.year), check, "error", message))
    if layout.shape in ("five-regions", "repeated-panels"):
        _regions(sheet, layout, p, tally)
    return tally


def _regions(sheet: Sheet, layout: Layout, p: int, tally: Tally) -> None:
    width = 2 * p - 1
    by_year: Dict[Tuple[int, int], Dict[str, List[YearRow]]] = {}
    for row in layout.rows:
        if row.region is not None:
            by_year.setdefault((row.panel, row.year), {}).setdefault(
                row.region, []).append(row)
    for (panel, year), blocks in by_year.items():
        if any(len(blocks.get(r, [])) != 1 for r in REGIONS):
            continue
        five = [blocks[r][0] for r in REGIONS]
        if not all(testable(row, width) for row in five):
            continue
        tally.region_tested += 1
        z = sum(c == "(Z)" for row in five for c in row.cells[1:p])
        allowed = 2 + Fraction(z, 2)
        for j in range(1, p):
            us = value(five[0].cells[j])
            parts = sum((value(row.cells[j]) for row in five[1:]), Fraction(0))
            if abs(us - parts) > allowed:
                tally.findings.append(Finding(
                    sheet.workbook, sheet.sheet, region_token("United States", panel),
                    str(year), "region-sum", "error",
                    f"column {col_name(j)}: United States {show(us)} but the four "
                    f"regions add to {show(parts)} (allowed {show(allowed)})"))
