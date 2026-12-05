"""Read the --grid-json input: a list of {"workbook", "sheet", "rows"}."""
import json
import math
from typing import Any, List

from .model import Cell, InputError, Sheet

KEYS = {"workbook", "sheet", "rows"}


def _reject_constant(name: str) -> Any:
    raise ValueError(name)


def _text(value: Any) -> bool:
    """A string that can be written as UTF-8 (no lone surrogate)."""
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _cell(value: Any) -> Cell:
    if _text(value):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise ValueError("cell")


def load_grid(data: bytes) -> List[Sheet]:
    """Parse grid JSON bytes; raise InputError on anything malformed."""
    try:
        text = data.decode("utf-8-sig")
        # Every number is read as a float: no int digit limit, no bool.
        top = json.loads(text, parse_int=float, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InputError("the grid JSON is not valid UTF-8 JSON") from None
    if not isinstance(top, list) or not top:
        raise InputError("the grid JSON is not a non-empty list")
    sheets: List[Sheet] = []
    for n, item in enumerate(top, 1):
        if not isinstance(item, dict) or set(item) != KEYS:
            raise InputError(f"grid item {n} is not an object with exactly "
                             "workbook, sheet and rows")
        workbook, sheet, rows = item["workbook"], item["sheet"], item["rows"]
        if not (_text(workbook) and workbook.strip()
                and _text(sheet) and sheet.strip()):
            raise InputError(f"grid item {n} needs a non-empty workbook and sheet")
        if not isinstance(rows, list) or not all(isinstance(r, list) for r in rows):
            raise InputError(f"grid item {n} rows is not a list of lists")
        try:
            grid = [[_cell(c) for c in r] for r in rows]
        except ValueError:
            raise InputError(f"grid item {n} has a cell that is not a "
                             "finite number or a text") from None
        sheets.append(Sheet(workbook, sheet, grid))
    return sheets
