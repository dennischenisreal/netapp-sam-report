from collections import Counter, defaultdict
from datetime import datetime
import math
import re


COMPARISON_VERSION = "1.0.0"
ACTIVE_TABLES = {"nodes", "volumes", "network_ports", "fg_members", "fg_groups", "fg_nodes", "fabricpool"}
STABLE_IDENTITIES = {"source_resource_id", "resolved_source_parent", "resolved_parent_and_node", "evidence_mapped"}
UNKNOWN = {None, "", "unknown", "not_declared", "N/A", "NA"}


def unknown(value):
    return value is None or isinstance(value, str) and value in UNKNOWN


def number(value):
    return type(value) in {int, float} and math.isfinite(value)


def sample_key(record):
    return (record["site"], record["period"], record["batch_id"], record["revision"])


def command(record):
    if record["object_type"] != "fabricpool":
        return ""
    direction = str(record.get("source_values", {}).get("方向", ""))
    for operation in ("GET_MULTIRANGE", "PUT", "GET"):
        if re.search(r"\b" + operation + r"\b", direction):
            return operation
    return "UNKNOWN_COMMAND"


def object_key(record):
    return (record["site"], record["object_type"], record["object_id"], command(record))


def stamp(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Comparison timestamps require explicit timezone")
    return parsed


def month_index(period):
    parsed = datetime.strptime(period, "%Y%m")
    return parsed.year * 12 + parsed.month - 1


def month_axis(periods):
    first, last = min(map(month_index, periods)), max(map(month_index, periods))
    return [f"{index // 12:04d}{index % 12 + 1:02d}" for index in range(first, last + 1)]


def reference(record):
    if record is None:
        return None
    return {"sample": list(sample_key(record)), "object_id": record["object_id"],
            "source": record["source"], "window": record["window"]}


def timing(previous, current):
    prior_start = stamp(previous["window"].get("start"))
    prior_end = stamp(previous["window"].get("end"))
    start = stamp(current["window"].get("start"))
    end = stamp(current["window"].get("end"))
    prior_month = prior_start.strftime("%Y%m") if prior_start else previous["period"]
    current_month = start.strftime("%Y%m") if start else current["period"]
    months = month_index(current_month) - month_index(prior_month)
    relationship = "same_month_batch" if months == 0 else ("adjacent_month" if months == 1 else "since_last_valid_sample")
    result = {"relationship": relationship, "calendar_months": months, "elapsed_days": None,
              "previous_sample": list(sample_key(previous)), "current_sample": list(sample_key(current))}
    reasons = []
    blocked = []
    if None in (prior_start, prior_end, start, end):
        reasons.append("source_window_unknown")
    else:
        result["elapsed_days"] = (start - prior_start).total_seconds() / 86400
        if start <= prior_start or start < prior_end or prior_end <= prior_start or end <= start:
            blocked.append("overlapping_or_non_independent_window")
        if start.timetz() != prior_start.timetz():
            reasons.append("sampling_time_of_day_changed")
        if (start.weekday() < 5) != (prior_start.weekday() < 5):
            reasons.append("sampling_day_class_changed")
        if end - start != prior_end - prior_start:
            reasons.append("requested_duration_changed")
    if months > 1:
        reasons.append("calendar_gap")
    if previous["source"]["sha256"] == current["source"]["sha256"]:
        blocked.append("same_source_not_independent")
    return result, reasons, blocked


def metric_gate(previous, current, metric_name):
    prior_metric = previous.get("metrics", {}).get(metric_name, {})
    metric = current.get("metrics", {}).get(metric_name, {})
    interval, reasons, blocked = timing(previous, current)
    if object_key(previous) != object_key(current):
        blocked.append("identity_or_command_changed")
    if prior_metric.get("unit") != metric.get("unit"):
        blocked.append("unit_changed")
    if not prior_metric.get("unit") or not metric.get("unit"):
        blocked.append("unit_unknown")
    for field in ("schema_version",):
        if previous.get(field) != current.get(field):
            blocked.append(field + "_changed")
    prior_versions, versions = previous.get("versions", {}), current.get("versions", {})
    for field in ("adapter", "source_calculation"):
        before, after = prior_versions.get(field), versions.get(field)
        if unknown(before) or unknown(after):
            reasons.append(field + "_unknown")
        elif before != after:
            blocked.append(field + "_changed")
    if unknown(prior_versions.get("source_software")) or unknown(versions.get("source_software")):
        reasons.append("source_software_unknown")
    elif prior_versions["source_software"] != versions["source_software"]:
        reasons.append("source_software_changed")
    if prior_metric.get("calibration_status") != metric.get("calibration_status"):
        blocked.append("calibration_changed")
    elif metric.get("calibration_status") not in {"validated", "validated_fixture_only"}:
        reasons.append("calibration_not_validated")
    if previous.get("_source_contract_sha") != current.get("_source_contract_sha"):
        reasons.append("source_contract_changed")
    if any(record.get("identity_status") not in STABLE_IDENTITIES for record in (previous, current)):
        blocked.append("identity_unresolved")
    if current["object_type"] == "fabricpool":
        if command(previous) != command(current) or command(current) == "UNKNOWN_COMMAND":
            blocked.append("cloud_command_unresolved_or_changed")
        if any(record.get("identity_status") != "evidence_mapped" or
               not (record.get("identity_evidence") or {}).get("evidence") for record in (previous, current)):
            blocked.append("cloud_backend_mapping_unconfirmed")
        reasons.append("cloud_tiering_attribution_unconfirmed")
    for record in (previous, current):
        if record.get("observation_state") == "no_nonzero_activity_observed":
            blocked.append("no_nonzero_activity_observed")
    duration_before, duration_after = prior_metric.get("valid_minutes"), metric.get("valid_minutes")
    if not number(duration_before) or not number(duration_after):
        reasons.append("metric_specific_duration_unknown")
    elif duration_before <= 0 or duration_after <= 0:
        blocked.append("no_valid_metric_duration")
    elif not math.isclose(duration_before, duration_after, rel_tol=1e-9, abs_tol=1e-6):
        reasons.append("metric_duration_changed")
    if prior_metric.get("duration_header") != metric.get("duration_header"):
        blocked.append("duration_definition_changed")
    if any(not metric_value.get("valid_start") or not metric_value.get("valid_end")
           for metric_value in (prior_metric, metric)):
        reasons.append("metric_bounds_unknown")
    else:
        before_start, after_start = stamp(prior_metric["valid_start"]), stamp(metric["valid_start"])
        before_end, after_end = stamp(prior_metric["valid_end"]), stamp(metric["valid_end"])
        if before_end <= before_start or after_end <= after_start:
            blocked.append("invalid_metric_bounds")
        elif before_start.timetz() != after_start.timetz() or before_end - before_start != after_end - after_start:
            reasons.append("metric_effective_window_changed")
    table_name = current["object_type"]
    source_before, source_after = previous.get("source_values", {}), current.get("source_values", {})
    if table_name == "network_ports":
        if source_before.get("链路速度 Gb/s") != source_after.get("链路速度 Gb/s"):
            reasons.append("link_speed_changed")
        for field in ("端口用途（Role）", "端口用途", "ASUP 物理 Role", "所属 IFGRP", "ASUP 端口类型"):
            if source_before.get(field) != source_after.get(field):
                reasons.append("port_configuration_changed")
    if table_name in {"volumes", "fg_members"}:
        for field in ("卷类型", "所属节点", "节点", "Aggregate"):
            if source_before.get(field) != source_after.get(field):
                reasons.append("object_placement_or_type_changed")
        if previous.get("parent_id") != current.get("parent_id"):
            reasons.append("parent_changed")
    if table_name.startswith("fg_"):
        for field in ("实收成员数", "共同有效成员数", "本节点成员数"):
            if source_before.get(field) != source_after.get(field):
                reasons.append("flexgroup_membership_changed")
        if previous.get("_member_set") != current.get("_member_set"):
            reasons.append("flexgroup_member_set_changed")
        conclusions = " ".join(str(values.get(field, "")) for values in (source_before, source_after)
                               for field in ("观察结论", "相对热点标记"))
        if "低负载" in conclusions:
            reasons.append("flexgroup_low_activity_no_imbalance_conclusion")
        if "不足" in conclusions or "无法" in conclusions:
            reasons.append("flexgroup_source_qualification_limited")
    threshold_key = None
    if metric_name.startswith("cpu_high"):
        threshold_key = "cpu_high"
    elif metric_name.startswith("high_latency") or metric_name == "slowest_member_high_latency_minutes":
        threshold_key = "volume_latency_ms"
    elif metric_name.startswith(("rx_high", "tx_high")):
        threshold_key = "network_direction_ratio"
    elif metric_name.startswith(("skew_", "hotspot_")):
        threshold_key = "flexgroup_rule"
    if threshold_key:
        before = previous.get("source_thresholds", {}).get(threshold_key)
        after = current.get("source_thresholds", {}).get(threshold_key)
        if unknown(before) or unknown(after):
            reasons.append("threshold_not_versioned")
            if "source_contract_changed" in reasons:
                blocked.append("threshold_contract_changed")
        elif before != after:
            blocked.append("source_threshold_changed")
    if previous["source"].get("schema_fingerprint") != current["source"].get("schema_fingerprint"):
        reasons.append("source_header_schema_changed")
    return interval, sorted(set(reasons)), sorted(set(blocked))


def compare_metric(previous, current, metric_name, state="observed"):
    metric = current.get("metrics", {}).get(metric_name, {}) if current else {}
    prior_metric = previous.get("metrics", {}).get(metric_name, {}) if previous else {}
    result = {"status": "not_comparable", "reasons": [], "current": metric.get("value"),
              "previous": prior_metric.get("value"), "unit": metric.get("unit") or prior_metric.get("unit"),
              "absolute_change": None, "relative_change": None, "relative_missing_reason": None,
              "percentage_point_change": None, "interval": None,
              "previous_source": previous["source"] if previous else None,
              "previous_window": previous["window"] if previous else None,
              "interpretation": "sampling_statistics_only_not_causal"}
    if current is None:
        result["reasons"] = [state]
        return result
    if not number(metric.get("value")):
        result["reasons"] = [metric.get("missing_reason") or "metric_not_observed"]
        return result
    if previous is None:
        result["status"] = "baseline_only" if state == "baseline_only" else "not_comparable"
        result["reasons"] = ["metric_first_observation" if state == "observed" else state]
        if current.get("identity_status") not in STABLE_IDENTITIES:
            result["reasons"].append("identity_unresolved")
        if current["object_type"] == "fabricpool" and current.get("identity_status") != "evidence_mapped":
            result["reasons"].append("cloud_backend_mapping_unconfirmed")
        return result
    interval, reasons, blocked = metric_gate(previous, current, metric_name)
    result["interval"] = interval
    if not number(prior_metric.get("value")):
        blocked.append(prior_metric.get("missing_reason") or "previous_metric_missing")
    result["reasons"] = sorted(set(reasons + blocked))
    if blocked:
        return result
    result["status"] = "descriptive_only" if reasons else "comparable"
    delta = metric["value"] - prior_metric["value"]
    if not number(delta):
        result["status"] = "not_comparable"
        result["reasons"].append("numeric_overflow")
        return result
    result["absolute_change"] = delta
    if prior_metric["value"] > 0:
        relative = delta / prior_metric["value"]
        result["relative_change"] = relative if number(relative) else None
        if result["relative_change"] is None:
            result["relative_missing_reason"] = "numeric_overflow"
    else:
        result["relative_missing_reason"] = "zero_baseline" if prior_metric["value"] == 0 else "nonpositive_baseline"
    if metric.get("unit") == "ratio":
        points = delta * 100
        result["percentage_point_change"] = points if number(points) else None
    return result


def derived(record):
    output = {}
    metrics = record.get("metrics", {})
    for name, metric in metrics.items():
        if not name.endswith("_increment"):
            continue
        duration = metric.get("valid_minutes")
        available = number(metric.get("value")) and metric["value"] >= 0 and number(duration) and duration > 0
        output[name + "_per_minute"] = {"value": metric["value"] / duration if available else None,
                                      "unit": "count/minute", "valid_minutes": duration,
                                      "denominator_source": metric.get("duration_header"),
                                      "missing_reason": None if available else "metric_denominator_or_value_unavailable"}
    if "cpu_high_minutes" in metrics:
        numerator, denominator = metrics["cpu_high_minutes"], metrics.get("cpu_mean", {})
        duration = denominator.get("valid_minutes")
        aligned = numerator.get("valid_start") and numerator.get("valid_start") == denominator.get("valid_start") and numerator.get("valid_end") == denominator.get("valid_end")
        available = aligned and number(numerator.get("value")) and number(duration) and 0 < duration and 0 <= numerator["value"] <= duration
        output["cpu_high_fraction"] = {"value": numerator["value"] / duration if available else None,
                                       "unit": "ratio", "valid_minutes": duration,
                                       "missing_reason": None if available else "precise_aligned_cpu_denominator_unavailable"}
    return output


def validate_records(records, view):
    if view not in {"monthly", "batch"}:
        raise ValueError("view must be monthly or batch")
    unique = set()
    selections = defaultdict(set)
    for record in records:
        datetime.strptime(record["period"], "%Y%m")
        if record["object_type"] not in ACTIVE_TABLES:
            continue
        identity = (sample_key(record), object_key(record))
        if identity in unique:
            raise ValueError("Duplicate observation identity; select inputs explicitly")
        unique.add(identity)
        grouping = (record["site"], record["period"]) if view == "monthly" else (
            record["site"], record["period"], record["batch_id"]
        )
        selections[grouping].add(sample_key(record))
        for metric in record["metrics"].values():
            if metric.get("value") is not None and not number(metric["value"]):
                raise ValueError("Canonical metric must be finite numeric or null")
    if any(len(choices) > 1 for choices in selections.values()):
        raise ValueError("Ambiguous monthly batch or batch revision; provide explicit selection")


def identity_review(samples, site_samples):
    fields = {
        "nodes": ("集群", "节点"), "volumes": ("集群", "SVM", "逻辑卷"),
        "network_ports": ("集群", "节点", "端口"), "fg_members": ("集群", "SVM", "成员卷"),
        "fg_groups": ("集群", "SVM", "卷"), "fg_nodes": ("集群", "SVM", "卷", "承载节点"),
        "fabricpool": ("集群", "节点"),
    }
    result = []
    for site, selected in site_samples.items():
        ordered = sorted(selected, key=lambda item: (item[0][1], item[1], item[0][2]))
        for (previous, prior_start), (current, start) in zip(ordered, ordered[1:]):
            before, after = defaultdict(set), defaultdict(set)
            for target, sample in ((before, previous), (after, current)):
                for record in samples[sample]:
                    values = record.get("source_values", {})
                    display = tuple(values.get(field) for field in fields[record["object_type"]])
                    key = (record["object_type"], display, command(record))
                    if all(display):
                        target[key].add(record["object_id"])
            for key in before.keys() & after.keys():
                missing, new = before[key] - after[key], after[key] - before[key]
                if missing and new:
                    result.append({
                        "site": site, "module": key[0], "display_key": list(key[1]), "command": key[2],
                        "previous_sample": list(previous), "current_sample": list(current),
                        "previous_ids": sorted(missing), "current_ids": sorted(new),
                        "status": "review_candidate_not_a_mapping",
                        "reason": "same_display_context_does_not_prove_same_resource_or_backend",
                    })
    return result


def build_comparison(records, view="monthly"):
    validate_records(records, view)
    active = [dict(record) for record in records if record["object_type"] in ACTIVE_TABLES]
    if not active:
        raise ValueError("No first-version performance records")
    samples = defaultdict(list)
    objects = defaultdict(dict)
    for record in active:
        samples[sample_key(record)].append(record)
        objects[object_key(record)][sample_key(record)] = record
    memberships = defaultdict(set)
    for record in active:
        if record["object_type"] == "fg_members" and record.get("parent_id"):
            memberships[(sample_key(record), record["parent_id"])].add(record["object_id"])
    for record in active:
        if record["object_type"].startswith("fg_"):
            parent_id = record.get("parent_id") or record["object_id"]
            record["_member_set"] = sorted(memberships[(sample_key(record), parent_id)])
    axis = month_axis({record["period"] for record in active})
    site_samples = defaultdict(list)
    for sample, rows in samples.items():
        starts = [row["window"]["start"] for row in rows if row["window"].get("start")]
        site_samples[sample[0]].append((sample, min(starts) if starts else sample[1]))
    timelines = {}
    for site, selected in site_samples.items():
        if view == "monthly":
            by_period = {sample[1]: sample for sample, start in selected}
            timelines[site] = [(period, by_period.get(period)) for period in axis]
        else:
            timelines[site] = [(sample[1], sample) for sample, start in sorted(selected, key=lambda item: (item[0][1], item[1], item[0][2]))]
    observations = []
    for identity, by_sample in sorted(objects.items()):
        site, table_name, object_id, operation = identity
        names = sorted({name for record in by_sample.values() for name in record["metrics"]})
        last_valid = {}
        seen_object = False
        for position, (period, selected) in enumerate(timelines[site]):
            current = by_sample.get(selected)
            state = "observed" if current else ("object_not_observed" if selected else "site_period_not_observed")
            if current and not seen_object:
                state = "baseline_only" if position == 0 else "new_observation"
            latest_record = current or next(iter(by_sample.values()))
            source_values = latest_record.get("source_values", {})
            metrics = {name: compare_metric(last_valid.get(name), current, name, state) for name in names}
            observations.append({
                "site": site, "period": period, "sample": list(selected) if selected else None,
                "object_type": table_name, "object_id": object_id, "command": operation,
                "state": state, "current_source": reference(current),
                "display": {key: source_values.get(key) for key in (
                    "集群", "节点", "SVM", "逻辑卷", "卷", "成员卷", "端口", "卷类型"
                )},
                "metrics": metrics, "derived": derived(current) if current else {},
            })
            if current:
                seen_object = True
                for name, metric in current["metrics"].items():
                    if number(metric.get("value")):
                        last_valid[name] = current
    module_counts = defaultdict(Counter)
    for observation in observations:
        for metric in observation["metrics"].values():
            batch = tuple(observation["sample"] or ()) if view == "batch" else ()
            module_counts[(observation["site"], observation["period"], observation["object_type"], batch)][metric["status"]] += 1
    return {"comparison_version": COMPARISON_VERSION, "view": view, "axis": axis,
            "mode": "baseline_only" if len(samples) == len(site_samples) else "sampling_comparison",
            "observations": observations,
            "identity_review_candidates": identity_review(samples, site_samples),
            "module_summary": [{"site": key[0], "period": key[1], "module": key[2],
                                **({"sample": list(key[3])} if key[3] else {}), "metric_status_counts": dict(counts)}
                               for key, counts in sorted(module_counts.items())],
            "limitations": ["No interpolation, deletion inference, causal correction, forecasting or cross-object aggregation.",
                            "Unknown versions/calibration/windows restrict comparison per metric, not just per report."]}
