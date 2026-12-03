from collections import Counter, defaultdict
from datetime import datetime
import math

from . import ADAPTER_VERSION, SCHEMA_VERSION
from .metrics import ATTRIBUTES, REGISTRY, label
from .pa_adapter import fingerprint


def numeric(raw, present=True):
    if not present:
        return None, "column_absent"
    if raw is None or raw == "":
        return None, "blank_source"
    if isinstance(raw, str) and raw.strip().upper() in {"N/A", "NA", "NAN", "-", "—"}:
        return None, "source_na"
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None, "non_numeric_source"
    if not math.isfinite(raw):
        return None, "non_finite_source"
    return raw, None


def timestamp(raw):
    if raw is None or str(raw).strip().upper() in {"", "N/A"}:
        return None
    parsed = datetime.fromisoformat(str(raw))
    if parsed.tzinfo is None:
        return parsed.isoformat() + "+08:00"
    return parsed.isoformat()


def parent_key(values, member=False):
    return (values.get("集群"), values.get("SVM"), values.get("FlexGroup 大卷" if member else "卷"))


def normalize(parsed, entry, mappings=None):
    mappings = mappings or {}
    issues = list(parsed["issues"])
    tables = parsed["tables"]
    parent_ids = defaultdict(set)
    parent_values = {}
    node_values = defaultdict(list)
    for row in tables.get("nodes", {}).get("records", []):
        values = row["values"]
        node_values[(values.get("集群"), values.get("节点"))].append(values)
    for row in tables.get("volumes", {}).get("records", []):
        values = row["values"]
        key = (values.get("集群"), values.get("SVM"), values.get("逻辑卷"))
        if values.get("资源 ID"):
            parent_ids[key].add(values["资源 ID"])
            parent_values[key] = values
    for row in tables.get("fg_members", {}).get("records", []):
        values = row["values"]
        if values.get("大卷资源 ID"):
            parent_ids[parent_key(values, True)].add(values["大卷资源 ID"])
    output = []
    missing = Counter()
    missing_denominators = Counter()
    counts = {}
    sampling_months = set(entry.get("sampling_months", [entry["period"]]))
    actual_months = set()
    for table_name, table in tables.items():
        specs = REGISTRY[table_name]
        required = {
            "nodes": {"资源 ID", "窗口开始 UTC+08:00", "窗口结束 UTC+08:00", "平均 CPU 使用率"},
            "volumes": {"资源 ID", "卷类型", "窗口开始 UTC+08:00", "窗口结束 UTC+08:00", "平均 IOPS"},
            "network_ports": {"资源 ID", "窗口开始 UTC+08:00", "窗口结束 UTC+08:00"},
            "fg_members": {"资源 ID", "大卷资源 ID", "SVM"},
            "fabricpool": {"PA存储句柄", "PA实例", "平均 IOPS", "平均 IO MiB/s", "云端平均延迟 ms"},
        }.get(table_name, set())
        required_missing = sorted(required - set(table["headers"]))
        if required_missing:
            issues.append({"table": table_name, "code": "required_columns_absent", "severity": "error",
                           "columns": required_missing})
        known = ATTRIBUTES | {label(spec.header) for spec in specs}
        unknown = sorted(set(table["headers"]) - known)
        if unknown:
            issues.append({"table": table_name, "code": "unknown_columns_preserved", "severity": "warning", "columns": unknown})
        absent = [spec.name for spec in specs if label(spec.header) not in table["headers"]]
        if absent:
            issues.append({"table": table_name, "code": "metric_columns_absent", "severity": "warning", "metrics": absent})
        seen = set()
        counts[table_name] = len(table["records"])
        for row in table["records"]:
            values = row["values"]
            location = {"sheet": table["sheet"], "row": row["source_row"], "header_row": table["header_row"]}
            primary = values.get("资源 ID")
            if isinstance(primary, str) and primary.strip().upper() in {"", "N/A", "NA"}:
                primary = None
            if table_name in {"nodes", "aggregates", "volumes", "network_ports", "fg_members"} and not primary:
                issues.append({"table": table_name, **location, "code": "resource_identity_missing", "severity": "error"})
            identity_status = "source_resource_id" if primary else "identity_unresolved"
            parent_id = None
            node_id = None
            related = None
            if table_name in {"fg_groups", "fg_nodes", "hotspot_ranking", "fg_members"}:
                key = parent_key(values, table_name == "fg_members")
                candidates = parent_ids[key]
                if len(candidates) == 1:
                    parent_id = next(iter(candidates))
                    related = parent_values.get(key)
                elif table_name != "hotspot_ranking":
                    issues.append({"table": table_name, **location, "code": "parent_identity_unresolved", "severity": "error"})
                if table_name in {"fg_groups", "hotspot_ranking"} and parent_id:
                    primary = parent_id
                    identity_status = "resolved_source_parent"
                if table_name == "fg_nodes" and parent_id:
                    node_candidates = node_values[(values.get("集群"), values.get("承载节点"))]
                    if len(node_candidates) == 1:
                        node_id = node_candidates[0].get("资源 ID")
                    if node_id:
                        primary = parent_id + "|hosting-node|" + node_id
                        identity_status = "resolved_parent_and_node"
                    else:
                        issues.append({"table": table_name, **location, "code": "hosting_node_unresolved", "severity": "error"})
            if table_name in {"fabricpool", "protocols"} or not primary:
                primary = "batch-local:" + fingerprint({
                    "site": entry["site"], "period": entry["period"],
                    "batch": entry["batch_id"], "revision": entry["revision"],
                    "sha": entry["expected_sha256"], "table": table_name,
                    "row": row["source_row"],
                })
                identity_status = "batch_local_unconfirmed"
            mapping = mappings.get((entry["site"], table_name, primary))
            source_id = primary
            if mapping:
                primary = mapping["target_id"]
                identity_status = "evidence_mapped"
            unique = (primary, values.get("排名维度"))
            if unique in seen:
                issues.append({"table": table_name, **location, "code": "duplicate_identity", "severity": "error"})
            seen.add(unique)
            node_name = values.get("节点")
            candidates = node_values.get((values.get("集群"), node_name), [])
            if related is None and len(candidates) == 1:
                related = candidates[0]
            window_values = values if values.get("窗口开始 UTC+08:00") else (related or {})
            window_origin = "source_row" if window_values is values else ("linked_source_object" if related else "unknown")
            try:
                start = timestamp(window_values.get("窗口开始 UTC+08:00"))
                end = timestamp(window_values.get("窗口结束 UTC+08:00"))
                valid_start = timestamp(values.get("有效开始 UTC+08:00"))
                valid_end = timestamp(values.get("有效结束 UTC+08:00"))
                sample = timestamp(values.get("采样日期"))
                if start and end and start >= end:
                    raise ValueError("window start must precede end")
                if table_name in {"nodes", "volumes", "network_ports"} and (not start or not end):
                    raise ValueError("required source window absent")
                months = {point[:7].replace("-", "") for point in (start, end, sample) if point}
                if not months.issubset(sampling_months):
                    raise ValueError("sample window does not belong to declared sampling months")
                actual_months.update(months)
            except (ValueError, TypeError) as error:
                issues.append({"table": table_name, **location, "code": "invalid_or_cross_period_window", "severity": "error", "detail": str(error)})
                start = end = valid_start = valid_end = sample = None
            observation = "observed"
            if table_name == "fabricpool":
                observation = (
                    "no_nonzero_activity_observed" if "无有效非零" in str(values.get("方向"))
                    else "observed_cloud_io_attribution_unconfirmed"
                )
            metrics = {}
            for spec in specs:
                header = label(spec.header)
                raw = values.get(header)
                value, reason = numeric(raw, header in values)
                if observation == "no_nonzero_activity_observed" and value is None:
                    reason = observation
                if reason:
                    missing[f"{table_name}.{reason}"] += 1
                duration, duration_reason = numeric(values.get(spec.basis), spec.basis in values)
                if spec.basis == "not_declared":
                    duration_reason = "metric_specific_duration_not_declared"
                if duration is not None and duration < 0:
                    duration, duration_reason = None, "negative_duration"
                if duration_reason:
                    missing_denominators[f"{table_name}.{spec.name}"] += 1
                if reason in {"non_numeric_source", "non_finite_source"}:
                    issues.append({"table": table_name, **location, "code": reason, "metric": spec.name, "severity": "error"})
                metrics[spec.name] = {
                    "raw": raw, "value": value, "unit": spec.unit, "missing_reason": reason,
                    "source_header": header, "valid_minutes": duration,
                    "duration_header": None if spec.basis == "not_declared" else spec.basis,
                    "duration_missing_reason": duration_reason,
                    "valid_start": None, "valid_end": None,
                    "bounds_status": "metric_bounds_not_declared",
                    "calibration_status": spec.calibration,
                }
            record = {
                "schema_version": SCHEMA_VERSION,
                "site": entry["site"], "period": entry["period"], "batch_id": entry["batch_id"],
                "revision": entry["revision"], "object_type": table_name, "object_id": primary,
                "source_object_id": source_id, "identity_status": identity_status,
                "identity_evidence": mapping, "parent_id": parent_id, "hosting_node_id": node_id,
                "source": {"entry_id": entry["entry_id"], "sha256": entry["expected_sha256"], **location,
                           "schema_fingerprint": table["schema_fingerprint"]},
                "window": {"start": start, "end": end, "origin": window_origin, "timezone": "Asia/Shanghai",
                           "sample_date": sample, "source_valid_start": valid_start, "source_valid_end": valid_end},
                "versions": {"adapter": ADAPTER_VERSION, "source_software": "unknown", "source_calculation": "unknown"},
                "observation_state": observation,
                "business_hotspot_eligible": table_name == "volumes" and
                    values.get("卷类型") not in {None, "", "N/A", "NA"} and
                    "根卷" not in str(values.get("卷类型")),
                "source_thresholds": {"cpu_high": values.get("CPU 高负载阈值"),
                                      "other_thresholds": "see_preserved_source_notes"},
                "metrics": metrics,
                "source_values": values,
            }
            output.append(record)
    return {
        "records": output,
        "quality": {"entry_id": entry["entry_id"], "site": entry["site"], "counts": counts,
                    "actual_sampling_months": sorted(actual_months),
                    "issues": issues, "missing_metric_values": dict(missing),
                    "missing_metric_denominators": dict(missing_denominators),
                    "identity_states": dict(Counter(row["identity_status"] for row in output)),
                    "cloud_states": dict(Counter(row["observation_state"] for row in output if row["object_type"] == "fabricpool"))},
        "source_notes": parsed["notes"],
    }
