# chars-table-check

Offline layout and arithmetic checker for U.S. Census Characteristics of New Housing tables.

[![Checks](https://github.com/bde-labs/chars-table-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/chars-table-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero core dependencies; optional `xlrd==2.0.2` for `.xls` workbooks):

```sh
# Run without installing on a grid JSON file
uvx --from git+https://github.com/bde-labs/chars-table-check chars-table-check --grid-json path/to/grid.json

# Or install as a CLI command (add [xls] to also read .xls files)
pipx install git+https://github.com/bde-labs/chars-table-check
chars-table-check --grid-json path/to/grid.json

# Or clone the repository and run on the bundled synthetic sample
git clone https://github.com/bde-labs/chars-table-check.git && cd chars-table-check
python3 -B -m chars_table_check --grid-json samples/valid-grid.json
```

The bundled synthetic sample exits 0:

```text
sheets workbooks=1 sheets=1 five-regions=1 repeated-panels=0 us-only=0 no-regions=0 other=0
rows testable=5 skipped=0 nonadditive-sheets=0 region-years-tested=1
result errors=0 warnings=0 infos=0
```

## Overview

An offline checker for the U.S. Census Bureau's "Characteristics of New Housing" workbooks (`<name>_cust.xls`, the yearly tables on new houses by region: bedrooms, bathrooms, heating, air conditioning, wall material, floor area, lot size, financing and more). It tests whether each sheet reads cleanly and whether its numbers agree with themselves: the categories add up to the total, the percents add up and match the counts, and the four regions add up to the United States.

This is an engineering demo. It does layout checks and arithmetic only. It is not housing, lending or investment advice. The Census Bureau's published tables are the authority; when this tool and the Census Bureau disagree, the Census Bureau wins. The tolerances below were measured on the files published in 2026; the Census Bureau does not publish them.

It reads only the files you name, writes nothing, and never uses the network. Python 3.9 or later. No Census file is included.

## Run

```sh
python3 -B -m chars_table_check [--json] PATH...
python3 -B -m chars_table_check [--json] --grid-json FILE
```

Each PATH is an `.xls` file or a directory; a directory is read for its `*.xls` files (not its subdirectories). Reading `.xls` files needs `xlrd` 2.0.2 (`pip install -r requirements.txt` or the `[xls]` extra); only `chars_table_check/reader.py` imports it. Without it, an `.xls` PATH exits 2 with a one-line message.

`--grid-json FILE` needs nothing beyond the standard library. FILE is a JSON list of `{"workbook": ..., "sheet": ..., "rows": [[...], ...]}` objects; each cell is a number, a text, or `""` for an empty cell.

Each finding is one line: `<workbook> <sheet> <region> <year> <check> <severity>: <message>`. The region is `United_States`, `Northeast`, `Midwest`, `South` or `West`, with `/2`, `/3` ... for the second and later panels of a sheet that repeats the five regions; `-` means the whole sheet. Spaces and control characters in a workbook or sheet name are printed as `_`. After the findings come a `sheets` line (counts by shape), a `rows` line and a `result` line. `--json` prints one JSON object instead.

Exit codes: 0 when there is no error, 1 when there is at least one error, 2 for a usage problem, a file that is not a readable `.xls`, or malformed grid JSON.

## How a sheet is read

- The sheet title is in A1.
- A region row has an empty column A and `United States`, `Northeast`, `Midwest`, `South` or `West` in column B. The order of these rows gives the shape: `five-regions` (the five once, in that order), `repeated-panels` (that set two to four times), `us-only`, `no-regions`, or anything else (`other`, a `layout` error).
- A year row has a whole number from 1900 to 2100 in column A.
- The cell in rows 1 to 8, column B or later, that contains "Percent distribution" (any capitals) starts the percent block. Column B is the count total, the columns up to the percent block are the categories, and the percent block has the same width (percent total, then one percent per category). A sheet with no such cell is a median or average table: `no-percent` (info), and only the layout is checked.
- In a year row of a percent sheet, every block cell is a number smaller than 1e15 in size or `(Z)` (less than 500 units or 0.5 percent), `(NA)` or `(S)` (withheld), and every cell after the block is empty. Anything else is a `layout` error for that row.

## What it checks

- `layout`: the rules above (`error`); `year-dup` (`error`) when a year appears twice in one region block; `region-years` (`warning`) when a year is in some but not all of the five blocks of a panel; `us-longer` (`info`) when only the United States block starts earlier than the four regions.
- `total` and `percent-total` (`error`): a row is testable when it holds no `(NA)` or `(S)`. `(Z)` counts as 0. With `k` categories and `z` cells of `(Z)` in the compared block, the categories may differ from the total by up to `ceil((k+1)/2) + z/2`, and (for `k` of 2 or more) the percents from the percent total by up to `ceil(k/2) + z/2`.
- `percent-count` (`error`): when the total is at least 50, each category percent may differ from `100 x count / total` by up to `1 + 50/total`, plus `50/total` when the count is `(Z)`.
- `nonadditive` (`info`): when a sheet has at least 20 testable rows and 5 percent or more of them fail the same one of those three, the sheet gets one line instead of row errors, and no `region-sum` check. Some sheets allow more than one answer per house or hold subtotal columns.
- `region-sum` (`error`): on `five-regions` and `repeated-panels` sheets, for each year where all five rows are testable, each count column of the United States row may differ from the sum of the four regions by up to `2 + z/2`, where `z` counts the `(Z)` cells in the count blocks of the five rows.

All arithmetic is exact (`fractions.Fraction`).

## Not checked

The relative standard error rows, the median and average values, the price-range panels beyond their layout, and anything about the housing market.

## Tests

`bash check` runs the unit tests offline. They use made-up grids only, need no `xlrd` and no `.xls` file, and fake the `xlrd` module to test the reader. The reader was run by hand on real workbooks with `xlrd` 2.0.2; `check` does not run it on a real file.

## Contributing

Bug reports and feature requests are welcome in [Issues](https://github.com/bde-labs/chars-table-check/issues). Questions and general discussion belong in [Discussions](https://github.com/bde-labs/chars-table-check/discussions).
