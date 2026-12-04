from datetime import date, datetime
import hashlib
import io
import json

from openpyxl import load_workbook

from .metrics import label


TABLES = {
    "nodes": ("Node", {"集群", "节点", "采样日期"}),
    "aggregates": ("Aggr", {"集群", "节点", "Aggregate"}),
    "volumes": ("Volume", {"集群", "SVM", "逻辑卷"}),
    "network_ports": ("Network Port", {"集群", "节点", "端口"}),
    "fg_members": ("FlexGroup", {"集群", "成员卷", "FlexGroup 大卷"}),
    "fg_groups": ("FlexGroup", {"集群", "SVM", "卷", "观察结论"}),
    "fg_nodes": ("FlexGroup", {"集群", "SVM", "卷", "承载节点"}),
    "fabricpool": ("FabricPool", {"集群", "节点", "方向"}),
    "protocols": ("协议与元数据", {"集群", "节点", "协议", "操作"}),
    "hotspot_ranking": ("热点卷分析", {"排名维度", "排名", "集群", "卷"}),
}


def fingerprint(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def scalar(value):
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return value


def read_workbook(payload):
    workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
    try:
        return parse_grids({
            sheet.title: [[scalar(cell) for cell in row] for row in sheet.iter_rows(values_only=True)]
            for sheet in workbook
        })
    finally:
        workbook.close()


def parse_grids(grids):
    result = {"tables": {}, "notes": grids.get("指标说明", []), "issues": []}
    headers_by_sheet = {}
    missing_fg_summaries = []
    for table_name, (sheet_name, signature) in TABLES.items():
        rows = grids.get(sheet_name)
        if rows is None:
            result["issues"].append({"table": table_name, "code": "sheet_absent", "severity": "error"})
            continue
        candidates = [
            index for index, row in enumerate(rows)
            if signature.issubset({label(value) for value in row if isinstance(value, str)})
        ]
        if not candidates and table_name in {"fg_groups", "fg_nodes"}:
            missing_fg_summaries.append(table_name)
            continue
        if len(candidates) != 1:
            result["issues"].append({"table": table_name, "code": "header_ambiguous_or_absent", "severity": "error"})
            continue
        header_index = candidates[0]
        cells = rows[header_index]
        last_column = max(index for index, value in enumerate(cells) if value is not None)
        original = cells[:last_column + 1]
        headers = [label(value) if value is not None else "" for value in original]
        if "" in headers or len(set(headers)) != len(headers):
            result["issues"].append({"table": table_name, "code": "header_blank_or_duplicate", "severity": "error"})
            continue
        headers_by_sheet.setdefault(sheet_name, []).append((header_index, table_name, headers, original))
    for sheet_name, definitions in headers_by_sheet.items():
        definitions.sort()
        for position, (header_index, table_name, headers, original) in enumerate(definitions):
            end_index = definitions[position + 1][0] if position + 1 < len(definitions) else len(grids[sheet_name])
            records = []
            annotations = []
            for row_index in range(header_index + 1, end_index):
                row = grids[sheet_name][row_index]
                populated = [value for value in row if value is not None]
                if not populated:
                    continue
                if len(populated) == 1 and isinstance(populated[0], str):
                    annotations.append({"source_row": row_index + 1, "value": populated[0]})
                    continue
                padded = list(row) + [None] * max(0, len(headers) - len(row))
                values = dict(zip(headers, padded))
                if not values.get("集群"):
                    result["issues"].append({"table": table_name, "row": row_index + 1, "code": "cluster_missing", "severity": "error"})
                extra = padded[len(headers):]
                if any(value is not None for value in extra):
                    result["issues"].append({"table": table_name, "row": row_index + 1, "code": "unlabelled_cells", "severity": "error"})
                records.append({"source_row": row_index + 1, "values": values})
            result["tables"][table_name] = {
                "sheet": sheet_name,
                "header_row": header_index + 1,
                "headers": headers,
                "original_headers": original,
                "schema_fingerprint": fingerprint(headers),
                "annotations": annotations,
                "records": records,
            }
    # PA omits both derived summaries for a batch with no FlexGroup members.
    # Require a valid, empty member table before treating an omitted summary as empty.
    members = result["tables"].get("fg_members")
    if len(missing_fg_summaries) != 2 or members is None or members["records"]:
        result["issues"].extend(
            {"table": name, "code": "header_ambiguous_or_absent", "severity": "error"}
            for name in missing_fg_summaries
        )
    return result
