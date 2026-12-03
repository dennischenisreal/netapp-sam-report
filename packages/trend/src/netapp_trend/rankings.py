from collections import defaultdict

from .comparison import command, number, object_key, sample_key


RANK_METRICS = {
    "nodes": ("cpu_mean", "iops_mean", "latency_mean"),
    "volumes": ("iops_mean", "throughput_mean", "latency_mean"),
    "network_ports": ("rx_utilization_mean", "tx_utilization_mean", "rx_errors_increment", "tx_errors_increment"),
    "fg_groups": ("iops_cv", "throughput_cv", "hottest_iops_share"),
    "fg_members": ("iops_peer_ratio", "throughput_peer_ratio"),
    "fg_nodes": ("iops_normalized", "throughput_normalized"),
    "fabricpool": ("iops_mean", "throughput_mean", "latency_mean"),
}
PROPOSED_ACTIVITY_POLICY = {
    "approved": False, "min_iops": 100, "min_throughput_mib_s": 1, "latency_ms": 10,
    "logic": "iops_or_throughput", "require_aligned_windows": True,
}


def validate_policy(policy):
    expected = set(PROPOSED_ACTIVITY_POLICY)
    if set(policy) != expected or type(policy["approved"]) is not bool or policy["require_aligned_windows"] is not True:
        raise ValueError("Activity policy requires explicit approval flag and aligned-window requirement")
    if policy["logic"] != "iops_or_throughput":
        raise ValueError("Unsupported activity gate logic")
    for field in ("min_iops", "min_throughput_mib_s", "latency_ms"):
        if not number(policy[field]) or policy[field] <= 0:
            raise ValueError("Activity thresholds must be positive finite numbers")


def latency_context(record, policy):
    metrics = record["metrics"]
    latency = metrics.get("latency_mean", {})
    iops = metrics.get("iops_mean", {})
    throughput = metrics.get("throughput_mean", {})
    busy = (
        number(iops.get("value")) and iops["value"] >= policy["min_iops"] or
        number(throughput.get("value")) and throughput["value"] >= policy["min_throughput_mib_s"]
    )
    low = (number(iops.get("value")) and number(throughput.get("value")) and
           iops["value"] < policy["min_iops"] and throughput["value"] < policy["min_throughput_mib_s"])
    load_metric = iops if number(iops.get("value")) and iops["value"] >= policy["min_iops"] else throughput
    aligned = (
        latency.get("valid_start") and latency.get("valid_end") and
        latency.get("valid_start") == load_metric.get("valid_start") and
        latency.get("valid_end") == load_metric.get("valid_end") and
        number(latency.get("valid_minutes")) and number(load_metric.get("valid_minutes")) and
        latency["valid_minutes"] > 0 and latency["valid_minutes"] == load_metric["valid_minutes"]
    )
    return {"iops": iops.get("value"), "throughput_mib_s": throughput.get("value"),
            "latency_ms": latency.get("value"), "draft_low_activity_hint": bool(low),
            "window_alignment": "confirmed" if aligned else "unconfirmed",
            "busy_high_latency": bool(policy["approved"] and aligned and busy and
                                      number(latency.get("value")) and latency["value"] > policy["latency_ms"]),
            "classification": "approved_rule" if policy["approved"] else "draft_not_adopted"}


def row_view(record, metric_name, policy):
    return {
        "object_id": record["object_id"], "object_type": record["object_type"], "command": command(record),
        "sample": list(sample_key(record)), "value": record["metrics"][metric_name]["value"],
        "unit": record["metrics"][metric_name]["unit"], "source": record["source"],
        "window": record["window"], "calibration_status": record["metrics"][metric_name].get("calibration_status"),
        "identity_status": record["identity_status"],
        "display": {field: record.get("source_values", {}).get(field) for field in (
            "集群", "节点", "SVM", "逻辑卷", "卷", "成员卷", "端口"
        )},
        "latency_context": latency_context(record, policy) if metric_name == "latency_mean" and record["object_type"] == "volumes" else None,
        "meaning": "source_statistic_ranking_not_fault_or_causal_conclusion",
    }


def build_rankings(records, comparison, top_n=10, focus=None, activity_policy=None):
    if type(top_n) is not int or not 1 <= top_n <= 100:
        raise ValueError("top_n must be 1..100")
    policy = dict(activity_policy or PROPOSED_ACTIVITY_POLICY)
    validate_policy(policy)
    focus = focus or []
    if any(item.get("object_type") not in RANK_METRICS or
           not item.get("site") or not item.get("object_id") for item in focus):
        raise ValueError("Focus requires site, first-version module and object_id")
    focus_keys = [(item["site"], item["object_type"], item["object_id"]) for item in focus]
    if len(focus_keys) != len(set(focus_keys)):
        raise ValueError("Duplicate focus identity")
    eligible = [record for record in records if record["object_type"] in RANK_METRICS and
                (record["object_type"] != "volumes" or record.get("business_hotspot_eligible") is True)]
    sample_sort = {}
    for record in records:
        key = sample_key(record)
        start = record.get("window", {}).get("start") or record["period"]
        sample_sort[key] = min(sample_sort.get(key, start), start)
    ordered = sorted(sample_sort, key=lambda key: (key[1], sample_sort[key], key[2], key[3]))
    latest = {site: next(sample for sample in reversed(ordered) if sample[0] == site) for site in {key[0] for key in ordered}}
    scopes = defaultdict(lambda: defaultdict(list))
    for record in eligible:
        table_name = record["object_type"]
        cluster = record.get("source_values", {}).get("集群")
        for metric_name in RANK_METRICS[table_name]:
            metric = record["metrics"].get(metric_name, {})
            if not number(metric.get("value")):
                continue
            for scope in ("site", "cluster"):
                key = (record["site"], scope, cluster if scope == "cluster" else "", table_name, command(record), metric_name)
                scopes[key][sample_key(record)].append(record)
    comparison_lookup = {
        (item["site"], tuple(item["sample"]) if item["sample"] else None,
         item["object_type"], item["object_id"], item["command"]): item
        for item in comparison["observations"]
    }
    groups = []
    for key, by_sample in sorted(scopes.items()):
        site, scope, cluster, table_name, operation, metric_name = key
        rankings = {}
        for sample, rows in by_sample.items():
            rankings[sample] = sorted(rows, key=lambda row: (-row["metrics"][metric_name]["value"], row["object_id"]))[:top_n]
        latest_sample = latest[site]
        actual_latest_received = comparison["view"] == "batch" or latest_sample[1] == comparison["axis"][-1]
        current_top = rankings.get(latest_sample, []) if actual_latest_received else []
        history = {object_key(row): row for sample in ordered for row in rankings.get(sample, [])}
        previous_samples = [sample for sample in ordered if sample[0] == site and sample != latest_sample]
        previous_top = rankings.get(previous_samples[-1], []) if previous_samples else []
        current_ids = {row["object_id"] for row in current_top}
        previous_ids = {row["object_id"] for row in previous_top}
        observed_ids = {row["object_id"] for row in by_sample.get(latest_sample, [])}
        warming = []
        if actual_latest_received:
            for row in by_sample.get(latest_sample, []):
                observed = comparison_lookup.get((site, latest_sample, table_name, row["object_id"], operation), {})
                change = observed.get("metrics", {}).get(metric_name, {})
                if change.get("status") in {"comparable", "descriptive_only"} and number(change.get("absolute_change")) and change["absolute_change"] > 0:
                    warming.append({**row_view(row, metric_name, policy),
                                    "change": change, "not_an_optimization_or_fault_verdict": True})
        warming.sort(key=lambda row: (-row["change"]["absolute_change"], row["object_id"]))
        series_keys = set(history)
        history_series = [item for item in comparison["observations"]
                          if (item["site"], item["object_type"], item["object_id"], item["command"]) in series_keys]
        low_activity = []
        busy_latency = []
        if table_name == "volumes" and metric_name == "latency_mean" and actual_latest_received:
            for row in by_sample.get(latest_sample, []):
                view = row_view(row, metric_name, policy)
                context = view["latency_context"]
                if context["draft_low_activity_hint"]:
                    low_activity.append(view)
                if context["busy_high_latency"]:
                    busy_latency.append(view)
            low_activity.sort(key=lambda row: (-row["value"], row["object_id"]))
            busy_latency.sort(key=lambda row: (-row["value"], row["object_id"]))
        groups.append({
            "site": site, "scope": scope, "cluster": cluster, "object_type": table_name,
            "command": operation, "metric": metric_name, "latest_received_sample": list(latest_sample),
            "latest_period_received": actual_latest_received,
            "latest_top": [row_view(row, metric_name, policy) for row in current_top],
            "historical_top_ids": sorted({row["object_id"] for row in history.values()}),
            "historical_series": [
                {"period": item["period"], "sample": item["sample"], "object_id": item["object_id"],
                 "state": item["state"], "metric": item["metrics"].get(metric_name)} for item in history_series
            ],
            "top_membership": {
                "interpretation": "rank_membership_only_not_object_creation_or_deletion",
                "persistent": sorted(current_ids & previous_ids) if previous_samples and actual_latest_received else [],
                "entered": sorted(current_ids - previous_ids) if previous_samples and actual_latest_received else [],
                "left": sorted((previous_ids & observed_ids) - current_ids) if previous_samples and actual_latest_received else [],
                "not_observed": sorted(previous_ids - observed_ids) if previous_samples and actual_latest_received else [],
            },
            "warming_top": warming[:top_n],
            "low_activity_latency_hints": low_activity[:top_n],
            "busy_high_latency": {"status": "enabled" if policy["approved"] else "awaiting_policy_review",
                                  "entries": busy_latency[:top_n]},
        })
    focused = []
    for site, table_name, object_id in focus_keys:
        series = [item for item in comparison["observations"] if
                  (item["site"], item["object_type"], item["object_id"]) == (site, table_name, object_id)]
        focused.append({"site": site, "object_type": table_name, "object_id": object_id,
                        "status": "observed_in_history" if series else "not_observed",
                        "series": series})
    return {"top_n": top_n, "activity_policy": policy,
            "activity_policy_warning": "Candidate thresholds are not adopted until explicitly approved; source statistics may have different windows.",
            "groups": groups, "focus": focused,
            "aggregation": "disabled_no_sums_or_latency_averages"}
