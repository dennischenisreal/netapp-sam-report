import argparse
from copy import deepcopy
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import sys


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
from netapp_trend.comparison import build_comparison, compare_metric, derived
from netapp_trend.comparison_io import save_json, selection_records
from netapp_trend.catalog import sha256
from netapp_trend.pa_adapter import fingerprint
from netapp_trend.rankings import build_rankings, PROPOSED_ACTIVITY_POLICY


def fixture(period, value, table="nodes", metric="cpu_mean", unit="ratio", object_id="EXAMPLE-OBJECT", batch="EXAMPLE-BATCH-1"):
    sample_dates = {"202401": "2024-01-15", "202402": "2024-02-12", "202403": "2024-03-11"}
    start = datetime.fromisoformat(sample_dates[period] + "T09:00:00+08:00")
    end = start + timedelta(hours=2)
    return {
        "schema_version": "1.0.0", "site": "EXAMPLE-SITE", "period": period, "batch_id": batch,
        "revision": 1, "object_type": table, "object_id": object_id,
        "source_object_id": object_id, "identity_status": "source_resource_id",
        "identity_evidence": None, "parent_id": None,
        "source": {"entry_id": period + batch, "sha256": fingerprint([period, batch]),
                   "sheet": "EXAMPLE", "row": 6, "schema_fingerprint": "EXAMPLE-HEADER"},
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "versions": {"adapter": "pa-workbook/1.0.0", "source_calculation": "EXAMPLE-CALC-1",
                     "source_software": "EXAMPLE-SOFTWARE-1"},
        "source_thresholds": {"cpu_high": 0.7, "volume_latency_ms": 10,
                              "network_direction_ratio": 0.7, "flexgroup_rule": "EXAMPLE-RULE-1"},
        "source_values": {"集群": "EXAMPLE-CLUSTER", "节点": "EXAMPLE-NODE", "卷类型": "FlexVol",
                          "逻辑卷": object_id, "SVM": "EXAMPLE-SVM"},
        "observation_state": "observed", "business_hotspot_eligible": table == "volumes",
        "_source_contract_sha": "EXAMPLE-CONTRACT",
        "metrics": {metric: {"raw": value, "value": value, "unit": unit,
                             "missing_reason": "source_na" if value is None else None,
                             "valid_minutes": 120, "duration_header": "EXAMPLE-COMMON-MINUTES",
                             "valid_start": start.isoformat(), "valid_end": end.isoformat(),
                             "calibration_status": "validated_fixture_only"}},
    }


def add_metric(record, name, value, unit):
    metric = deepcopy(next(iter(record["metrics"].values())))
    metric.update(value=value, raw=value, unit=unit, missing_reason=None)
    record["metrics"][name] = metric


def run_validation(output):
    if not output.resolve().is_relative_to((PROJECT / ".local" / "synthetic").resolve()):
        raise ValueError("Synthetic evidence must remain under .local/synthetic")
    output.mkdir(parents=True, exist_ok=False)
    checks = []
    examples = []

    def check(name, condition):
        if not condition:
            raise AssertionError(name)
        checks.append(name)

    def rejects(name, operation):
        try:
            operation()
        except ValueError:
            checks.append(name)
        else:
            raise AssertionError(name)

    def demo(title, prior, current, metric_name):
        result = compare_metric(prior, current, metric_name)
        examples.append({"title": title, "synthetic_only": True, "result": result})
        return result

    try:
        prior, current = fixture("202401", 0.4), fixture("202402", 0.55)
        result = demo("CPU 40%→55%：+15个百分点，不是+15%", prior, current, "cpu_mean")
        check("comparable_adjacent_month", result["status"] == "comparable")
        check("percentage_points_vs_relative", math.isclose(result["percentage_point_change"], 15) and math.isclose(result["relative_change"], 0.375))
        check("actual_elapsed_days", result["interval"]["elapsed_days"] == 28)
        baseline = build_comparison([prior])
        check("single_period_no_delta", baseline["observations"][0]["metrics"]["cpu_mean"]["absolute_change"] is None and baseline["mode"] == "baseline_only")
        zero = demo("零基数：绝对差可算，相对变化N/A", fixture("202401", 0), current, "cpu_mean")
        check("zero_baseline_relative_missing", zero["relative_change"] is None and zero["relative_missing_reason"] == "zero_baseline" and math.isclose(zero["absolute_change"], 0.55))
        gap = demo("1月→3月：距上次有效采样，不称月环比", prior, fixture("202403", 0.6), "cpu_mean")
        check("nonadjacent_label", gap["interval"]["relationship"] == "since_last_valid_sample")
        missing = fixture("202402", None)
        comparison = build_comparison([prior, missing, fixture("202403", 0.6)])
        check("NA_gap_not_zero", comparison["observations"][1]["metrics"]["cpu_mean"]["current"] is None)
        check("last_valid_metric_not_last_row", comparison["observations"][2]["metrics"]["cpu_mean"]["previous"] == 0.4)
        comparison = build_comparison([prior, fixture("202403", 0.6)])
        check("missing_calendar_month_explicit", comparison["axis"] == ["202401", "202402", "202403"] and comparison["observations"][1]["state"] == "site_period_not_observed")
        changed = deepcopy(current)
        changed["object_id"] = "EXAMPLE-NEW-IDENTITY"
        comparison = build_comparison([prior, changed])
        check("new_identity_not_joined", all(metric["absolute_change"] is None for row in comparison["observations"] for metric in row["metrics"].values()))
        check("missing_object_not_deletion", any(row["state"] == "object_not_observed" for row in comparison["observations"]))
        check("new_observation_not_creation", any(row["state"] == "new_observation" for row in comparison["observations"]))
        check("direct_identity_mismatch_blocked", compare_metric(prior, changed, "cpu_mean")["status"] == "not_comparable")
        check("same_name_new_ID_review_only", len(comparison["identity_review_candidates"]) == 1)
        renamed = deepcopy(current)
        renamed["source_values"]["节点"] = "EXAMPLE-RENAMED-NODE"
        check("stable_ID_survives_display_rename", compare_metric(prior, renamed, "cpu_mean")["status"] == "comparable")
        changed = deepcopy(current)
        changed["versions"]["source_calculation"] = "EXAMPLE-CALC-2"
        result = demo("计算口径变化：禁止静默计算趋势", prior, changed, "cpu_mean")
        check("calculation_version_changed_blocked", result["absolute_change"] is None and "source_calculation_changed" in result["reasons"])
        changed = deepcopy(current)
        changed["versions"]["source_calculation"] = "unknown"
        check("unknown_calculation_descriptive", compare_metric(prior, changed, "cpu_mean")["status"] == "descriptive_only")
        changed = deepcopy(current)
        changed["metrics"]["cpu_mean"]["unit"] = "percent"
        check("unit_changed_blocked", compare_metric(prior, changed, "cpu_mean")["status"] == "not_comparable")
        changed = deepcopy(current)
        changed["metrics"]["cpu_mean"]["unit"] = None
        check("unknown_unit_blocked", "unit_unknown" in compare_metric(prior, changed, "cpu_mean")["reasons"])
        changed = deepcopy(current)
        changed["metrics"]["cpu_mean"]["calibration_status"] = "pending_same_window_calibration"
        check("calibration_transition_blocked", "calibration_changed" in compare_metric(prior, changed, "cpu_mean")["reasons"])
        changed = deepcopy(current)
        changed["window"]["start"] = "2024-02-12T10:00:00+08:00"
        changed["window"]["end"] = "2024-02-12T12:00:00+08:00"
        check("business_time_change_descriptive", compare_metric(prior, changed, "cpu_mean")["status"] == "descriptive_only")
        changed = deepcopy(current)
        changed["metrics"]["cpu_mean"]["valid_minutes"] = None
        check("missing_duration_not_inferred", "metric_specific_duration_unknown" in compare_metric(prior, changed, "cpu_mean")["reasons"])
        changed = deepcopy(current)
        changed["metrics"]["cpu_mean"]["valid_minutes"] = 0
        check("zero_valid_duration_blocked", "no_valid_metric_duration" in compare_metric(prior, changed, "cpu_mean")["reasons"])
        changed = deepcopy(current)
        changed["metrics"]["cpu_mean"]["valid_minutes"] = 60
        check("changed_duration_descriptive", compare_metric(prior, changed, "cpu_mean")["status"] == "descriptive_only")
        changed = deepcopy(current)
        changed["source"]["sha256"] = prior["source"]["sha256"]
        check("same_source_not_independent", "same_source_not_independent" in compare_metric(prior, changed, "cpu_mean")["reasons"])
        second = fixture("202401", 0.6, batch="EXAMPLE-BATCH-2")
        second["window"] = {"start": "2024-01-22T09:00:00+08:00", "end": "2024-01-22T11:00:00+08:00"}
        second["metrics"]["cpu_mean"].update(valid_start=second["window"]["start"], valid_end=second["window"]["end"])
        rejects("same_month_requires_selection", lambda: build_comparison([prior, second]))
        comparison = build_comparison([prior, second], "batch")
        check("same_month_batch_mode", comparison["observations"][1]["metrics"]["cpu_mean"]["interval"]["relationship"] == "same_month_batch")
        examples.append({"title": "同月两个不同采样窗口（合成）：仅批次差异", "synthetic_only": True,
                         "result": comparison["observations"][1]["metrics"]["cpu_mean"]})
        reprocessed = deepcopy(second)
        reprocessed["window"] = deepcopy(prior["window"])
        check("same_window_reprocessing_blocked", "overlapping_or_non_independent_window" in
              compare_metric(prior, reprocessed, "cpu_mean")["reasons"])
        rerun = deepcopy(prior)
        rerun["revision"] = 2
        rejects("revision_ambiguity_rejected", lambda: build_comparison([prior, rerun], "batch"))
        rejects("duplicate_observations_rejected", lambda: build_comparison([prior, prior]))
        selected_path = output / "EXAMPLE-selection.json"
        save_json(selected_path, {"selection_version": "1.0", "samples": [second]})
        check("explicit_selection_resolves_month", len(selection_records([prior, second], selected_path)) == 1)
        duration_prior = fixture("202401", 5, metric="cpu_high_minutes", unit="minute")
        duration_current = fixture("202402", 10, metric="cpu_high_minutes", unit="minute")
        duration_current["source_thresholds"]["cpu_high"] = 0.8
        check("threshold_change_blocked", "source_threshold_changed" in compare_metric(duration_prior, duration_current, "cpu_high_minutes")["reasons"])
        add_metric(duration_prior, "cpu_mean", 0.4, "ratio")
        add_metric(duration_current, "cpu_mean", 0.5, "ratio")
        comparison = build_comparison([duration_prior, duration_current])
        check("threshold_blocks_only_affected_metric", comparison["observations"][1]["metrics"]["cpu_mean"]["status"] == "comparable")
        threshold_prior = fixture("202401", 5, metric="high_latency_minutes", unit="minute")
        threshold_current = fixture("202402", 10, metric="high_latency_minutes", unit="minute")
        threshold_prior["source_thresholds"].pop("volume_latency_ms")
        threshold_current["source_thresholds"].pop("volume_latency_ms")
        threshold_current["_source_contract_sha"] = "EXAMPLE-CHANGED-CONTRACT"
        check("unknown_threshold_with_contract_change_blocked", "threshold_contract_changed" in
              compare_metric(threshold_prior, threshold_current, "high_latency_minutes")["reasons"])
        port_prior = fixture("202401", 0.2, table="network_ports", metric="rx_utilization_mean")
        port_current = fixture("202402", 0.5, table="network_ports", metric="rx_utilization_mean")
        port_prior["source_values"]["链路速度 Gb/s"] = 10
        port_current["source_values"]["链路速度 Gb/s"] = 25
        check("link_speed_change_descriptive", "link_speed_changed" in compare_metric(port_prior, port_current, "rx_utilization_mean")["reasons"])
        for field in ("端口用途", "ASUP 物理 Role"):
            before, after = deepcopy(port_prior), deepcopy(port_prior)
            after["period"] = port_current["period"]
            after["window"] = port_current["window"]
            after["source"] = port_current["source"]
            before["source_values"][field] = "data"
            after["source_values"][field] = "intercluster"
            result = compare_metric(before, after, "rx_utilization_mean")
            check("enriched_port_configuration:" + field, "port_configuration_changed" in result["reasons"] and
                  result["status"] == "descriptive_only")
        fg_prior = fixture("202401", 0.8, table="fg_groups", metric="iops_cv", unit="dimensionless")
        fg_current = fixture("202402", 0.4, table="fg_groups", metric="iops_cv", unit="dimensionless")
        fg_prior["source_values"]["实收成员数"] = 4
        fg_current["source_values"]["实收成员数"] = 8
        result = demo("FG扩成员后CV下降：不能直接归因于优化", fg_prior, fg_current, "iops_cv")
        check("FG_membership_annotated", "flexgroup_membership_changed" in result["reasons"] and result["status"] == "descriptive_only")
        member_prior = fixture("202401", 1, table="fg_members", metric="iops_peer_ratio", unit="multiple", object_id="EXAMPLE-MEMBER-1")
        member_current = fixture("202402", 1, table="fg_members", metric="iops_peer_ratio", unit="multiple", object_id="EXAMPLE-MEMBER-2")
        member_prior["parent_id"] = fg_prior["object_id"]
        member_current["parent_id"] = fg_current["object_id"]
        comparison = build_comparison([fg_prior, fg_current, member_prior, member_current])
        check("FG_member_set_change_even_same_count", any(
            "flexgroup_member_set_changed" in row["metrics"]["iops_cv"]["reasons"]
            for row in comparison["observations"] if row["object_type"] == "fg_groups"
        ))
        cloud_prior = fixture("202401", 20, table="fabricpool", metric="latency_mean", unit="ms")
        cloud_current = fixture("202402", 30, table="fabricpool", metric="latency_mean", unit="ms")
        for record in (cloud_prior, cloud_current):
            record["identity_status"] = "batch_local_unconfirmed"
            record["source_values"]["方向"] = "云端写入 PUT"
        result = demo("云端相同数值句柄：无映射不连接", cloud_prior, cloud_current, "latency_mean")
        check("unmapped_cloud_blocked", result["absolute_change"] is None and "cloud_backend_mapping_unconfirmed" in result["reasons"])
        for record in (cloud_prior, cloud_current):
            record["identity_status"] = "evidence_mapped"
            record["identity_evidence"] = {"evidence": "EXAMPLE-REVIEWED-MAPPING"}
        check("mapped_cloud_descriptive_only", compare_metric(cloud_prior, cloud_current, "latency_mean")["status"] == "descriptive_only")
        cloud_current["source_values"]["方向"] = "云端读取 GET"
        check("PUT_GET_never_joined", compare_metric(cloud_prior, cloud_current, "latency_mean")["status"] == "not_comparable")
        cloud_current["metrics"]["latency_mean"]["value"] = None
        cloud_current["metrics"]["latency_mean"]["missing_reason"] = "no_nonzero_activity_observed"
        check("cloud_placeholder_not_zero", compare_metric(cloud_prior, cloud_current, "latency_mean")["current"] is None)
        missing_column = deepcopy(current)
        missing_column["metrics"]["cpu_mean"].update(value=None, missing_reason="column_absent")
        check("optional_column_missing_not_zero", compare_metric(prior, missing_column, "cpu_mean")["reasons"] == ["column_absent"])
        invalid = deepcopy(current)
        invalid["metrics"]["cpu_mean"]["value"] = float("nan")
        rejects("nonfinite_canonical_rejected", lambda: build_comparison([prior, invalid]))
        huge_prior = fixture("202401", -1e308)
        huge_current = fixture("202402", 1e308)
        check("numeric_overflow_not_emitted", compare_metric(huge_prior, huge_current, "cpu_mean")["absolute_change"] is None)
        port = fixture("202401", 10, table="network_ports", metric="rx_errors_increment", unit="count")
        port["metrics"]["rx_errors_increment"]["valid_minutes"] = None
        check("error_rate_requires_exact_denominator", derived(port)["rx_errors_increment_per_minute"]["value"] is None)
        port["metrics"]["rx_errors_increment"]["valid_minutes"] = 5
        check("error_rate_with_exact_denominator", derived(port)["rx_errors_increment_per_minute"]["value"] == 2)
        duration_prior["metrics"]["cpu_mean"]["valid_minutes"] = None
        check("CPU_ratio_not_from_coverage", derived(duration_prior)["cpu_high_fraction"]["value"] is None)
        volume_prior = fixture("202401", 100, table="volumes", metric="iops_mean", unit="ops/s")
        volume_current = fixture("202402", 200, table="volumes", metric="iops_mean", unit="ops/s")
        new_volume = fixture("202402", 50, table="volumes", metric="iops_mean", unit="ops/s", object_id="EXAMPLE-NEW-VOLUME")
        root_volume = fixture("202402", 9999, table="volumes", metric="iops_mean", unit="ops/s", object_id="EXAMPLE-ROOT")
        root_volume["business_hotspot_eligible"] = False
        add_metric(volume_prior, "latency_mean", 20, "ms")
        add_metric(volume_current, "latency_mean", 30, "ms")
        add_metric(volume_current, "throughput_mean", 2, "MiB/s")
        add_metric(volume_prior, "throughput_mean", 1, "MiB/s")
        add_metric(new_volume, "latency_mean", 40, "ms")
        add_metric(new_volume, "throughput_mean", 0.1, "MiB/s")
        rows = [volume_prior, volume_current, new_volume, root_volume]
        original_hash = fingerprint(rows)
        comparison = build_comparison(rows)
        check("input_records_not_mutated", fingerprint(rows) == original_hash)
        ranking = build_rankings(rows, comparison, top_n=1, focus=[
            {"site": "EXAMPLE-SITE", "object_type": "volumes", "object_id": "EXAMPLE-NEVER-OBSERVED"}
        ])
        top = next(group for group in ranking["groups"] if group["scope"] == "site" and group["metric"] == "iops_mean")
        check("latest_TOP_and_root_exclusion", top["latest_top"][0]["object_id"] == volume_current["object_id"])
        check("warming_absolute_delta", top["warming_top"][0]["change"]["absolute_change"] == 100)
        check("historical_TOP_full_series", len(top["historical_series"]) == 2)
        check("focus_unknown_retained", ranking["focus"][0]["status"] == "not_observed")
        latency = next(group for group in ranking["groups"] if group["scope"] == "site" and group["metric"] == "latency_mean")
        check("low_activity_latency_separate", latency["low_activity_latency_hints"][0]["object_id"] == new_volume["object_id"])
        check("unapproved_busy_gate_disabled", latency["busy_high_latency"]["entries"] == [] and latency["busy_high_latency"]["status"] == "awaiting_policy_review")
        approved = {**PROPOSED_ACTIVITY_POLICY, "approved": True}
        ranking = build_rankings(rows, comparison, activity_policy=approved)
        latency = next(group for group in ranking["groups"] if group["scope"] == "site" and group["metric"] == "latency_mean")
        check("approved_busy_gate_aligned_only", len(latency["busy_high_latency"]["entries"]) == 1)
        volume_current["metrics"]["latency_mean"]["valid_start"] = None
        ranking = build_rankings(rows, build_comparison(rows), activity_policy=approved)
        latency = next(group for group in ranking["groups"] if group["scope"] == "site" and group["metric"] == "latency_mean")
        check("unaligned_windows_do_not_claim_busy", latency["busy_high_latency"]["entries"] == [])
        another_prior = fixture("202401", 1000, table="volumes", metric="iops_mean", unit="ops/s", object_id="EXAMPLE-DISAPPEARED")
        rows_missing = [volume_prior, volume_current, another_prior]
        ranking_missing = build_rankings(rows_missing, build_comparison(rows_missing), top_n=1)
        group = next(group for group in ranking_missing["groups"] if group["scope"] == "site" and group["metric"] == "iops_mean")
        check("unobserved_not_claimed_left_hotspot", group["top_membership"]["left"] == [] and group["top_membership"]["not_observed"] == ["EXAMPLE-DISAPPEARED"])
        other_site = fixture("202402", 0.5)
        other_site["site"] = "EXAMPLE-OTHER-SITE"
        ranking_missing_site = build_rankings([prior, other_site], build_comparison([prior, other_site]))
        check("missing_site_does_not_look_current", all(not group["latest_period_received"] and not group["latest_top"] for group in ranking_missing_site["groups"] if group["site"] == prior["site"]))
        rejects("focus_duplicates_rejected", lambda: build_rankings(rows, build_comparison(rows), focus=[
            {"site": "EXAMPLE-SITE", "object_type": "volumes", "object_id": "EXAMPLE-DUPLICATE"},
            {"site": "EXAMPLE-SITE", "object_type": "volumes", "object_id": "EXAMPLE-DUPLICATE"},
        ]))
        rejects("zero_top_n_rejected", lambda: build_rankings(rows, build_comparison(rows), top_n=0))
        rejects("deferred_module_focus_not_mislabeled_missing", lambda: build_rankings(rows, build_comparison(rows), focus=[
            {"site": "EXAMPLE-SITE", "object_type": "aggregates", "object_id": "EXAMPLE-DEFERRED"}
        ]))
        save_json(output / "examples.json", examples)
        save_json(output / "validation.json", {"status": "passed", "synthetic_only": True,
                                             "checks_count": len(checks), "checks": checks})
        lines = ["# 第2步合成案例：仅验证规则，不是客户性能结论", "",
                 "| 案例 | 状态 | 绝对差 | 相对变化 | 百分点差 |", "|---|---|---:|---:|---:|"]
        def display(value, percent=False):
            return "N/A" if value is None else (f"{value * 100:.6g}%" if percent else f"{value:.6g}")
        for example in examples:
            result = example["result"]
            lines.append(f"| {example['title']} | {result['status']} | {display(result['absolute_change'])} | "
                         f"{display(result['relative_change'], True)} | {display(result['percentage_point_change'])} |")
        lines.extend(["", f"通过 {len(checks)} 项合成检查。所有对象/版本/时间均为虚构；未来月份不代表已收到真实报告。",
                      "", "仅描述的差值是采样统计变化，不是业务校正或因果结论；空值不是0。"])
        (output / "SYNTHETIC_REVIEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        source_files = [Path(__file__).resolve(), *sorted((PROJECT / "src/netapp_trend").glob("*.py"))]
        save_json(output / "run.json", {
            "status": "passed", "synthetic_only": True, "python": sys.version,
            "code_sha256": {str(path.relative_to(PROJECT)).replace("\\", "/"): sha256(path.read_bytes())
                            for path in source_files},
            "outputs": {path.name: sha256(path.read_bytes()) for path in sorted(output.iterdir()) if path.is_file()},
        })
        return {"status": "passed", "checks_count": len(checks), "output": str(output)}
    except Exception as error:
        save_json(output / "failure.json", {"status": "failed", "synthetic_only": True, "error": str(error)})
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Isolated synthetic comparison verification, never customer history")
    parser.add_argument("--run-id", required=True)
    arguments = parser.parse_args()
    if not arguments.run_id.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Unsafe synthetic run_id")
    print(json.dumps(run_validation(PROJECT / ".local/synthetic" / arguments.run_id), ensure_ascii=False, indent=2))
