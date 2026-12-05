"""Shared types: a sheet grid, a finding and the input error."""
import re
from dataclasses import dataclass
from typing import List, Union

# A cell is a number (always a float), a text, or "" for an empty cell.
Cell = Union[float, str]

# Spaces and control characters in a name would break the one-line format.
_UNSAFE = re.compile(r"[\s\x00-\x1f\x7f]")


def safe(name: str) -> str:
    return _UNSAFE.sub("_", name)


@dataclass(frozen=True)
class Sheet:
    workbook: str
    sheet: str
    rows: List[List[Cell]]


@dataclass(frozen=True)
class Finding:
    workbook: str
    sheet: str
    region: str  # "-" when the line is about the whole sheet
    year: str  # "-" when the line is not about one year
    check: str
    severity: str  # "error", "warning" or "info"
    message: str

    def line(self) -> str:
        return (f"{safe(self.workbook)} {safe(self.sheet)} {self.region} {self.year} "
                f"{self.check} {self.severity}: {self.message}")


class InputError(Exception):
    """A file or argument the tool cannot use (exit 2)."""
