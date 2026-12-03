import argparse
import ast
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
from netapp_trend.catalog import read_json, sha256, verify_baseline
from netapp_trend.comparison_io import load_accepted_run, save_json
from netapp_trend.preview import accepted_comparison, html_document
from netapp_trend.preview_model import build_model, display_value, SECTIONS
from netapp_trend.preview_validation import validate_saved_preview


def verify(preview_root, input_run, comparison_run, baseline):
    checks = []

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

    preview_root = preview_root.resolve()
    check("output_isolated", preview_root.is_relative_to((PROJECT / ".local/previews").resolve()))
    check("no_failed_preview", not (preview_root / "failure.json").exists())
    manifest = read_json(preview_root / "run.json")
    for relative, digest in manifest["outputs"].items():
        path = (preview_root / relative).resolve()
        check("manifest:" + relative, path.is_relative_to(preview_root) and sha256(path.read_bytes()) == digest)
    for relative, digest in manifest["code_sha256"].items():
        check("presentation_code:" + relative, sha256((PROJECT / relative).read_bytes()) == digest)
    records, evidence = load_accepted_run(input_run)
    comparison, rankings, comparison_evidence = accepted_comparison(comparison_run, evidence)
    expected = build_model(records, comparison, rankings)
    model = read_json(preview_root / "report_model.json")
    check("matching_prepare_evidence", manifest["input_run"] == evidence)
    check("matching_comparison_evidence", manifest["comparison_run"] == comparison_evidence)
    check("all_site_records_and_metric_contracts", [site["records"] for site in expected["sites"]] ==
          [site["records"] for site in model["sites"]])
    check("no_duplicate_display_keys", len({record["key"] for site in model["sites"] for record in site["records"]}) ==
          sum(len(site["records"]) for site in model["sites"]))
    check("only_first_version_sections", set(model["sections"]) == set(SECTIONS))
    for value, expected in [(None, "n.a."), (0, 0), (999.999, 999.999), (1000, 1000),
                            (1000.01, 1000.01 / 1024), (1024, 1), (4096, 4)]:
        check("throughput_boundary:" + str(value), display_value({"value": value, "unit": "MiB/s"}) == expected)
    for site in model["sites"]:
        for table_name, section in model["sections"].items():
            table = next(item for item in site["tables"] if item["name"] == section["title"])
            rows = [record for record in site["records"] if record["object_type"] == table_name]
            for record, row in zip(rows, table["rows"]):
                for spec in section["metrics"]:
                    value = record["metrics"][spec["name"]]["value"]
                    header = spec["header"].replace("MiB/s", "（自动单位）") if spec["unit"] == "MiB/s" else spec["header"]
                    actual = row[table["headers"].index(header)]
                    expected_value = "n.a." if value is None else value / 1024 if spec["unit"] == "MiB/s" and value > 1000 else value
                    if actual != expected_value:
                        raise AssertionError("Presentation conversion differs from raw metric")
                    if spec["unit"] == "MiB/s":
                        raw = row[table["headers"].index("原值MiB/s：" + spec["header"])]
                        if raw != ("n.a." if value is None else value):
                            raise AssertionError("Raw throughput evidence changed")
            check(site["slug"] + ":" + table_name + ":display_and_raw_values", True)
    check("unapproved_gate_unchanged", model["activity_policy"] == rankings["activity_policy"] and
          model["activity_policy"]["approved"] is False)
    for site in model["sites"]:
        selected = site["records"]
        cloud = [record for record in selected if record["object_type"] == "fabricpool"]
        check(site["slug"] + ":unknown_cloud_not_zero", all(
            metric["value"] is None for record in cloud if record["command"] is None for metric in record["metrics"].values()))
        check(site["slug"] + ":unknown_cloud_label_not_command", all(
            "活动未知" in record["name"] for record in cloud if record["command"] is None))
        check(site["slug"] + ":roots_not_business", all(
            not record["business_hotspot_eligible"] for record in selected
            if record["source_values"].get("卷类型") == "节点根卷"))
        check(site["slug"] + ":fg_parent_links", all(
            any(parent["object_type"] == "fg_groups" and parent["object_id"] == record["parent_id"] for parent in selected)
            for record in selected if record["object_type"] in {"fg_members", "fg_nodes"}))
        check(site["slug"] + ":all_values_finite_json", "NaN" not in json.dumps(selected, allow_nan=False))
    altered = deepcopy(comparison)
    altered["observations"][0]["metrics"][next(iter(altered["observations"][0]["metrics"]))]["current"] = 123456789
    rejects("reject_mismatched_current_metric", lambda: build_model(records, altered, rankings))
    altered = deepcopy(comparison)
    altered["mode"] = "multi_period"
    rejects("reject_nonbaseline_mode", lambda: build_model(records, altered, rankings))
    altered = deepcopy(comparison)
    altered["observations"][0]["metrics"][next(iter(altered["observations"][0]["metrics"]))]["absolute_change"] = 1
    rejects("reject_fabricated_growth", lambda: build_model(records, altered, rankings))
    hostile = {"name": '</script><script>alert("EXAMPLE")</script>&'}
    document = html_document(hostile, "", "", "EXAMPLE")
    embedded = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', document, re.S)[1]
    check("hostile_text_roundtrip_without_script_breakout", json.loads(embedded) == hostile and "<script>" not in embedded)
    for path in sorted((PROJECT / "src/netapp_trend").glob("*.py")):
        ast.parse(path.read_text(encoding="utf-8"))
    check("python_sources_parse", True)
    frozen = verify_baseline(baseline)
    check("frozen_baseline_verified", bool(frozen["sources"]))
    validated = validate_saved_preview(preview_root, model)
    check("all_saved_workbook_cells", validated["passed"])
    return {"passed": True, "checks": len(checks), "details": checks,
            "saved_cell_checks": validated["cells_checked"],
            "sites": [{"site": site["site"], "slug": site["slug"], "counts": site["counts"],
                       "business_volumes": site["business_volumes"], "cloud_states": site["cloud_states"]} for site in model["sites"]],
            "preview_manifest_sha256": sha256((preview_root / "run.json").read_bytes()),
            "visual_review": "separate evidence required"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read-only private baseline preview regression")
    parser.add_argument("--preview", type=Path, required=True)
    parser.add_argument("--input-run", type=Path, required=True)
    parser.add_argument("--comparison-run", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    output = arguments.output.resolve()
    if not output.is_relative_to((PROJECT / ".local/validation").resolve()) or output.exists():
        raise ValueError("Verification output must be new and under .local/validation")
    result = verify(arguments.preview, arguments.input_run, arguments.comparison_run, arguments.baseline)
    output.parent.mkdir(parents=True, exist_ok=True)
    save_json(output, result)
    print(json.dumps({key: value for key, value in result.items() if key != "details"}, ensure_ascii=False, indent=2))
