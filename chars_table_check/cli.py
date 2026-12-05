"""Command line: python3 -B -m chars_table_check [--json] PATH... | --grid-json FILE."""
import json
import os
import sys
from typing import IO, Callable, Dict, List, Optional

from .arith import check_sheet
from .grid import load_grid
from .layout import SHAPES, read_layout
from .model import Finding, InputError, Sheet

USAGE = "usage: python3 -B -m chars_table_check [--json] (PATH... | --grid-json FILE)"
ReadXls = Callable[[str], List[Sheet]]


def _open_bytes(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()


def _default_read_xls(path: str) -> List[Sheet]:
    from .reader import read_xls
    return read_xls(path)


def _xls_files(paths: List[str]) -> List[str]:
    files: List[str] = []
    for path in paths:
        if os.path.isdir(path):
            try:
                names = os.listdir(path)
            except OSError:
                raise InputError(f"{path}: cannot read this directory") from None
            found = sorted(os.path.join(path, n) for n in names
                           if n.lower().endswith(".xls")
                           and os.path.isfile(os.path.join(path, n)))
            if not found:
                raise InputError(f"{path}: no .xls file in this directory")
            files.extend(found)
        elif os.path.isfile(path):
            files.append(path)
        else:
            raise InputError(f"{path}: no such file or directory")
    return files


def run(sheets: List[Sheet]) -> Dict[str, object]:
    findings: List[Finding] = []
    shapes = {name: 0 for name in SHAPES}
    testable = skipped = region_tested = nonadditive = 0
    for sheet in sheets:
        layout = read_layout(sheet)
        shapes[layout.shape] += 1
        tally = check_sheet(sheet, layout)
        findings.extend(layout.findings)
        findings.extend(tally.findings)
        testable += tally.testable
        skipped += tally.skipped
        region_tested += tally.region_tested
        nonadditive += tally.nonadditive
    severities = {s: sum(f.severity == s for f in findings)
                  for s in ("error", "warning", "info")}
    return {
        "findings": findings,
        "workbooks": len({s.workbook for s in sheets}),
        "sheets": len(sheets),
        "shapes": shapes,
        "rows": {"testable": testable, "skipped": skipped,
                 "region_tested": region_tested},
        "nonadditive": nonadditive,
        "result": severities,
    }


def main(argv: List[str], stdout: IO[str], stderr: IO[str],
         open_bytes: Callable[[str], bytes] = _open_bytes,
         read_xls: Optional[ReadXls] = None) -> int:
    as_json = False
    grid_file: Optional[str] = None
    paths: List[str] = []
    args = list(argv)
    try:
        while args:
            arg = args.pop(0)
            if arg == "--json" and not as_json:
                as_json = True
            elif arg == "--grid-json" and grid_file is None and args:
                grid_file = args.pop(0)
            elif arg.startswith("-"):
                raise InputError(USAGE)
            else:
                paths.append(arg)
        if (grid_file is None) == (not paths):
            raise InputError(USAGE)
        if grid_file is not None:
            try:
                data = open_bytes(grid_file)
            except OSError:
                raise InputError(f"{grid_file}: cannot read the file") from None
            sheets = load_grid(data)
        else:
            reader = read_xls or _default_read_xls
            sheets = []
            for path in _xls_files(paths):
                sheets.extend(reader(path))
    except InputError as problem:
        stderr.write(f"chars-table-check: {problem}\n")
        return 2
    report = run(sheets)
    findings: List[Finding] = report["findings"]  # type: ignore[assignment]
    result: Dict[str, int] = report["result"]  # type: ignore[assignment]
    if as_json:
        out = dict(report)
        out["findings"] = [f.__dict__ for f in findings]
        stdout.write(json.dumps(out, indent=2, sort_keys=True) + "\n")
    else:
        for f in findings:
            stdout.write(f.line() + "\n")
        shapes: Dict[str, int] = report["shapes"]  # type: ignore[assignment]
        rows: Dict[str, int] = report["rows"]  # type: ignore[assignment]
        stdout.write(f"sheets workbooks={report['workbooks']} sheets={report['sheets']} "
                     + " ".join(f"{k}={v}" for k, v in shapes.items()) + "\n")
        stdout.write(f"rows testable={rows['testable']} skipped={rows['skipped']} "
                     f"nonadditive-sheets={report['nonadditive']} "
                     f"region-years-tested={rows['region_tested']}\n")
        stdout.write(f"result errors={result['error']} warnings={result['warning']} "
                     f"infos={result['info']}\n")
    return 1 if result["error"] else 0


def main_cli() -> int:
    return main(sys.argv[1:], sys.stdout, sys.stderr)
