"""Read one sheet grid into region blocks of year rows, and check 1."""
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .model import Cell, Finding, Sheet

REGIONS = ("United States", "Northeast", "Midwest", "South", "West")
CODES = ("(Z)", "(NA)", "(S)")
LIMIT = 1e15  # a block number this large is a layout error, never arithmetic
SHAPES = ("five-regions", "repeated-panels", "us-only", "no-regions", "other")


@dataclass
class YearRow:
    region: Optional[str]  # None on a sheet with no region rows
    panel: int  # 1 for the first set of region blocks, 2 for the next ...
    year: int
    number: int  # sheet row number, 1-based
    cells: List[Cell]
    usable: bool = True  # False when the row has a layout error


@dataclass
class Layout:
    shape: str
    percent_col: Optional[int]  # 0-based column of "Percent distribution"
    usable: bool  # False when a sheet-level layout error stops the arithmetic
    rows: List[YearRow] = field(default_factory=list)
    findings: List[Finding] = field(default_factory=list)


def col_name(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def is_blank(cell: Cell) -> bool:
    return isinstance(cell, str) and cell.strip() == ""


def region_token(region: Optional[str], panel: int) -> str:
    if region is None:
        return "-"
    token = region.replace(" ", "_")
    return token if panel == 1 else f"{token}/{panel}"


def _shape(sequence: List[str]) -> str:
    if not sequence:
        return "no-regions"
    if all(r == "United States" for r in sequence):
        return "us-only"
    if list(sequence) == list(REGIONS):
        return "five-regions"
    panels, rest = divmod(len(sequence), 5)
    if rest == 0 and 2 <= panels <= 4 and list(sequence) == list(REGIONS) * panels:
        return "repeated-panels"
    return "other"


def read_layout(sheet: Sheet) -> Layout:
    rows = sheet.rows

    def finding(region: str, year: str, check: str, severity: str,
                message: str) -> Finding:
        return Finding(sheet.workbook, sheet.sheet, region, year, check,
                       severity, message)

    found: List[Finding] = []
    usable = True
    first = rows[0][0] if rows and rows[0] else ""
    if not isinstance(first, str) or first.strip() == "":
        found.append(finding("-", "-", "layout", "error", "A1 holds no title"))
        usable = False

    percent = [(r, c) for r, row in enumerate(rows[:8]) for c, cell in enumerate(row)
               if c > 0 and isinstance(cell, str)
               and "percent distribution" in cell.lower()]
    percent_col: Optional[int] = None
    if len(percent) > 1:
        found.append(finding("-", "-", "layout", "error",
                             "more than one Percent distribution cell in rows 1 to 8"))
        usable = False
    elif percent:
        percent_col = percent[0][1]
        if percent_col < 3:
            found.append(finding("-", "-", "layout", "error",
                                 f"Percent distribution in column {col_name(percent_col)} "
                                 "leaves no category column"))
            usable = False

    sequence: List[str] = []
    region: Optional[str] = None
    panel = 0
    year_rows: List[YearRow] = []
    has_regions = any(_is_region_row(row) for row in rows)
    for i, row in enumerate(rows):
        a = row[0] if row else ""
        if _is_region_row(row):
            region = str(row[1]).strip()
            sequence.append(region)
            if region == "United States" or panel == 0:
                panel += 1
            continue
        if not isinstance(a, float):
            continue
        if a != int(a) or not 1900 <= a <= 2100:
            found.append(finding(region_token(region, max(panel, 1)), "-", "layout",
                                 "error", f"row {i + 1}: column A holds {a:g}, "
                                 "not a year from 1900 to 2100"))
            continue
        if has_regions and not sequence:
            found.append(finding("-", str(int(a)), "layout", "error",
                                 f"row {i + 1}: year row before the first region row"))
            continue
        year_rows.append(YearRow(region, max(panel, 1), int(a), i + 1, row))

    shape = _shape(sequence)
    if shape == "other":
        found.append(finding("-", "-", "layout", "error",
                             "region rows are not five-regions, repeated-panels, "
                             "us-only or no-regions"))
        usable = False
    if not year_rows:
        found.append(finding("-", "-", "layout", "error", "no year row"))
        usable = False

    if percent_col is not None and usable:
        width = 2 * percent_col - 1  # column A, count block, percent block
        for yr in year_rows:
            reason = _cell_problem(yr.cells, width, yr.number)
            if reason:
                yr.usable = False
                found.append(finding(region_token(yr.region, yr.panel), str(yr.year),
                                     "layout", "error", reason))

    layout = Layout(shape, percent_col, usable, year_rows, found)
    if usable:
        layout.findings.extend(_year_findings(sheet, layout))
    if not percent:
        layout.findings.append(finding("-", "-", "no-percent", "info",
                                       "no Percent distribution cell in rows 1 to 8; "
                                       "only the layout is checked"))
    return layout


def _is_region_row(row: List[Cell]) -> bool:
    return (len(row) > 1 and is_blank(row[0]) and isinstance(row[1], str)
            and row[1].strip() in REGIONS)


def _cell_problem(cells: List[Cell], width: int, number: int) -> str:
    if len(cells) < width:
        return f"row {number} is shorter than the count and percent blocks"
    for c in range(1, width):
        cell = cells[c]
        if isinstance(cell, float):
            if abs(cell) >= LIMIT:
                return f"cell {col_name(c)}{number} is 1e15 or more in size"
        elif cell not in CODES:
            return f"cell {col_name(c)}{number} is not a number, (Z), (NA) or (S)"
    for c in range(width, len(cells)):
        if not is_blank(cells[c]):
            return f"cell {col_name(c)}{number} is outside the count and percent blocks"
    return ""


def _year_findings(sheet: Sheet, layout: Layout) -> List[Finding]:
    """year-dup, region-years and us-longer."""
    out: List[Finding] = []
    if layout.shape == "no-regions":
        return out
    blocks: Dict[Tuple[int, str], List[YearRow]] = {}
    for yr in layout.rows:
        blocks.setdefault((yr.panel, yr.region or "-"), []).append(yr)
    for (panel, region), block in blocks.items():
        counts = Counter(yr.year for yr in block)
        for year in sorted(y for y, n in counts.items() if n > 1):
            numbers = " and ".join(str(yr.number) for yr in block if yr.year == year)
            out.append(Finding(sheet.workbook, sheet.sheet, region_token(region, panel),
                               str(year), "year-dup", "error",
                               f"year {year} appears {counts[year]} times in this "
                               f"block (rows {numbers})"))
    if layout.shape not in ("five-regions", "repeated-panels"):
        return out
    for panel in sorted({p for p, _ in blocks}):
        years = {r: {yr.year for yr in blocks.get((panel, r), [])} for r in REGIONS}
        four = [years[r] for r in REGIONS[1:]]
        union4 = set.union(*four)
        us_extra = years["United States"] - union4
        if us_extra and union4 and max(us_extra) < min(union4):
            out.append(Finding(sheet.workbook, sheet.sheet,
                               region_token("United States", panel), "-", "us-longer",
                               "info", f"United States starts in {min(us_extra)}, the "
                               f"four regions start in {min(union4)}"))
            uneven = set.union(*years.values()) - us_extra
        else:
            uneven = set.union(*years.values())
        for year in sorted(uneven):
            have = [r for r in REGIONS if year in years[r]]
            if len(have) == 5:
                continue
            lack = [r for r in REGIONS if r not in have]
            out.append(Finding(sheet.workbook, sheet.sheet, region_token(have[0], panel),
                               str(year), "region-years", "warning",
                               f"year {year} is in {', '.join(have)} but not in "
                               f"{', '.join(lack)}"))
    return out
