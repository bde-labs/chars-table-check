"""The only module that reads .xls files. It needs xlrd 2.0.2.

check does not run this module on a real workbook (none is committed).
"""
import io
import os
from typing import List

from .model import Cell, InputError, Sheet


def read_xls(path: str) -> List[Sheet]:
    """Turn every sheet of one .xls workbook into a grid."""
    try:
        import xlrd  # imported here so the rest of the tool needs nothing
    except ImportError:
        raise InputError("reading .xls files needs xlrd 2.0.2 "
                         "(pip install xlrd==2.0.2)") from None
    name = os.path.basename(path)
    try:
        book = xlrd.open_workbook(path, logfile=io.StringIO())
        sheets: List[Sheet] = []
        for sh in book.sheets():
            rows: List[List[Cell]] = []
            for r in range(sh.nrows):
                row: List[Cell] = []
                for c in range(sh.ncols):
                    cell = sh.cell(r, c)
                    if cell.ctype == xlrd.XL_CELL_NUMBER:
                        row.append(float(cell.value))
                    elif cell.ctype == xlrd.XL_CELL_TEXT:
                        row.append(str(cell.value))
                    elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        row.append("")
                    else:  # date, boolean or error cell: never a table value
                        row.append(f"#cell-type-{cell.ctype}")
                rows.append(row)
            sheets.append(Sheet(name, sh.name, rows))
    except Exception:  # xlrd raises many types on a damaged file
        raise InputError(f"{name}: not a readable .xls file") from None
    return sheets
