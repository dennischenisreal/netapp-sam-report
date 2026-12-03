from datetime import datetime
import json
import math
from pathlib import Path
import re

from openpyxl import load_workbook


def equal_value(actual, expected, header):
    if isinstance(expected, str) and re.search("日期|开始|结束|时点", header) and re.match(r"\d{4}-\d\d-\d\d[T ]\d\d:", expected):
        parsed = datetime.fromisoformat(expected).replace(tzinfo=None)
        return isinstance(actual, datetime) and abs((actual - parsed).total_seconds()) < 0.002
    if isinstance(expected, (float, int)) and not isinstance(expected, bool):
        return isinstance(actual, (float, int)) and math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12)
    if expected is None or expected == "":
        return actual is None or actual == ""
    return actual == expected or (isinstance(expected, str) and expected.startswith(("=", "+", "@")) and actual == "'" + expected)


def validate_saved_preview(output, model):
    output = Path(output)
    checks = []
    cells_checked = 0
    for site in model["sites"]:
        document = (output / (site["slug"] + ".html")).read_text(encoding="utf-8")
        embedded = json.loads(re.search(r'<script id="report-data" type="application/json">(.*?)</script>', document, re.S)[1])
        if embedded["sites"][0]["records"] != site["records"]:
            raise ValueError("HTML model differs from shared model")
        checks.append(site["slug"] + ":html_exact_model")
        workbook = load_workbook(output / (site["slug"] + ".xlsx"), read_only=False, data_only=False)
        if workbook.sheetnames != [table["name"] for table in site["tables"]]:
            raise ValueError("Wrong sheet set/order")
        for index, table in enumerate(site["tables"]):
            sheet = workbook[table["name"]]
            if len(sheet.tables) != 1 or next(iter(sheet.tables.values())).autoFilter is None:
                raise ValueError("Missing native filter table")
            if index not in {0} and sheet.freeze_panes is None:
                raise ValueError("Missing frozen headers")
            for row_index, row in enumerate([table["headers"], *table["rows"]], 6):
                for column_index, expected in enumerate(row, 1):
                    cell = sheet.cell(row_index, column_index)
                    if not equal_value(cell.value, expected, table["headers"][column_index - 1]):
                        raise ValueError(f"XLSX value mismatch: {site['slug']} {table['name']} {cell.coordinate}")
                    if cell.data_type in {"f", "e"}:
                        raise ValueError("Unexpected formula/error in static baseline detail")
                    if row_index > 6:
                        unit = table["units"].get(str(column_index - 1))
                        if unit in {"ops/s", "count"} and cell.number_format != "#,##0":
                            raise ValueError("Integer display format missing")
                        if unit in {"ms", "raw_MiB/s"} and cell.number_format != "#,##0.00":
                            raise ValueError("Two-decimal display format missing")
                        if unit == "MiB/s":
                            display_unit = table["throughput_units"][str(column_index - 1)][row_index - 7]
                            if cell.number_format != '#,##0.00"' + " " + display_unit + '"':
                                raise ValueError("Throughput display unit differs from value")
                    cells_checked += 1
            if sheet.max_row < len(table["rows"]) + 6:
                raise ValueError("Rows truncated")
            checks.append(site["slug"] + ":" + table["name"] + ":all_cells")
        if len(workbook["性能总览"]._charts) != 1:
            raise ValueError("Missing native overview chart")
        workbook.close()
        checks.append(site["slug"] + ":native_chart_filter_panes")
    return {"passed": True, "checks": len(checks), "details": checks, "cells_checked": cells_checked,
            "scope": "all saved model cells, HTML exact records, native structure; visual review separate"}
