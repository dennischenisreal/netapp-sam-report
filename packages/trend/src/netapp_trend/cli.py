import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
import traceback

from . import ADAPTER_VERSION, SCHEMA_VERSION, __version__
from .catalog import load_catalog, load_identity_map, read_json, resolve_path, sha256, verified_payload, verify_baseline
from .metrics import REGISTRY
from .normalize import normalize
from .pa_adapter import read_workbook
from .comparison_io import compare_runs


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def quality_markdown(quality):
    lines = [
        "# 第1步：输入质量摘要", "", f"状态：**{quality['status']}**",
        "", "本次仅建立数据层；未生成趋势、环比、HTML 或 Excel 报表。",
        "", "| site | 节点 | 逻辑卷（含根卷） | 端口 | FG大卷 | FG成员 | FG节点分布 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in quality["inputs"]:
        counts = item["counts"]
        lines.append("| " + item["site"] + " | " + " | ".join(str(counts.get(name, 0)) for name in (
            "nodes", "volumes", "network_ports", "fg_groups", "fg_members", "fg_nodes"
        )) + " |")
    lines.extend([
        "", "## 质量与限制",
        "- 上表各 site 可能重叠，不汇总成跨site总量。仅代表各期采样窗口，不代表整月。",
        "- 原始值、源行号、SHA、实际请求窗、字段指纹均保留；真实0与N/A分开。",
        "- 未声明的指标专属有效分钟/边界保持未知，不从覆盖率反推CPU时长或错误速率。",
        "- FabricPool PUT仅为下沉相关云端写入；归属未确认，延迟待同窗校准。",
        "- 云端局部句柄/协议实例默认批次内身份；不自动连接跨期历史。",
        "- 源软件和计算版本未知，不以适配器版本冒充源版本。",
        "", "## 各输入检查",
    ])
    for item in quality["inputs"]:
        lines.extend(["", "### " + item["site"], f"- 数据行：{sum(item['counts'].values())}；结构错误："
                      f"{sum(issue['severity'] == 'error' for issue in item['issues'])}。",
                      "- 云端状态：" + json.dumps(item["cloud_states"], ensure_ascii=False),
                      "- 身份状态：" + json.dumps(item["identity_states"], ensure_ascii=False)])
        for issue in item["issues"]:
            lines.append("- " + json.dumps(issue, ensure_ascii=False))
    lines.extend(["", "## Review 确认项",
                  "- 目前只需确认字段与限制解释是否清楚；图表效果在第3步评审。",
                  "- 下一步执行第2步比较引擎；第二批到来前仍只展示基线，不制造月趋势。",
                  "- 身份映射、历史修订、指标口径变化或正式发布另行确认。", ""])
    return "\n".join(lines)


def prepare(config_path, catalog_path, run_id, baseline=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", run_id):
        raise ValueError("Unsafe run_id")
    config_path = Path(config_path).resolve()
    config = read_json(config_path)
    if config.get("timezone", "Asia/Shanghai") != "Asia/Shanghai":
        raise ValueError("Workbook adapter currently supports UTC+08:00 only")
    catalog_path = Path(catalog_path).resolve() if catalog_path else resolve_path(config_path.parent, config["catalog"])
    output = resolve_path(config_path.parent, config["runs_root"]) / run_id
    source_root = Path(__file__).resolve().parents[2]
    if not output.resolve().is_relative_to((source_root / ".local").resolve()):
        raise ValueError("Development runs must remain under project .local")
    output.mkdir(parents=True, exist_ok=False)
    try:
        baseline_manifest = verify_baseline(baseline) if baseline else None
        entries = load_catalog(catalog_path)
        mapping_path = config.get("identity_map")
        mapping_path = resolve_path(config_path.parent, mapping_path) if mapping_path else None
        mappings = load_identity_map(mapping_path)
        records = []
        quality_inputs = []
        source_details = []
        notes = {}
        for entry in entries:
            payload = verified_payload(entry)
            parsed = read_workbook(payload)
            normalized = normalize(parsed, entry, mappings)
            if baseline_manifest:
                baseline_source = [
                    item for item in baseline_manifest["sources"]
                    if item["site"] == entry["site"] and item["source_sha256"] == entry["expected_sha256"]
                ]
                if not baseline_source or entry["period"] != baseline_manifest["period"]:
                    raise ValueError("Catalog input does not match frozen baseline")
                if normalized["quality"]["counts"] != baseline_source[0]["summary"]["table_counts"]:
                    raise ValueError("Adapter row counts differ from frozen baseline inventory")
            records.extend(normalized["records"])
            quality_inputs.append(normalized["quality"])
            notes[entry["entry_id"]] = normalized["source_notes"]
            source_details.append({
                **entry, "size_bytes": len(payload),
                "tables": {name: {key: value for key, value in table.items() if key != "records"}
                           for name, table in parsed["tables"].items()},
            })
        errors = sum(issue["severity"] == "error" for item in quality_inputs for issue in item["issues"])
        quality = {"status": "rejected" if errors else "accepted_with_documented_limitations",
                   "scope": "step1_data_layer_only", "error_count": errors, "inputs": quality_inputs}
        write_json(output / "quality.json", quality)
        (output / "QUALITY_SUMMARY.md").write_text(quality_markdown(quality), encoding="utf-8")
        if errors:
            raise ValueError(f"Input quality gate rejected {errors} errors; see quality.json")
        write_json(output / "dataset.json", {"schema_version": SCHEMA_VERSION, "mode": "observations_only_no_comparison",
                                           "records": records})
        write_json(output / "batch_registry.json", source_details)
        write_json(output / "field_dictionary.json", {
            "schema_version": SCHEMA_VERSION, "adapter_version": ADAPTER_VERSION,
            "metrics": {name: [spec.to_dict() for spec in specs] for name, specs in REGISTRY.items()},
        })
        write_json(output / "source_notes.json", notes)
        code_hashes = {
            str(path.relative_to(source_root)).replace("\\", "/"): sha256(path.read_bytes())
            for path in sorted((source_root / "src" / "netapp_trend").glob("*.py"))
        }
        code_hashes["trend.py"] = sha256((source_root / "trend.py").read_bytes())
        manifest = {
            "status": quality["status"], "created_utc": datetime.now(timezone.utc).isoformat(),
            "package_version": __version__, "schema_version": SCHEMA_VERSION, "adapter_version": ADAPTER_VERSION,
            "python": sys.version, "config_sha256": sha256(config_path.read_bytes()),
            "catalog_sha256": sha256(catalog_path.read_bytes()), "code_sha256": code_hashes,
            "identity_map_sha256": sha256(mapping_path.read_bytes()) if mapping_path else None,
            "baseline_manifest_sha256": sha256((Path(baseline) / "manifest.json").read_bytes()) if baseline else None,
            "selected_entries": [entry["entry_id"] for entry in entries],
            "outputs": {path.name: sha256(path.read_bytes()) for path in sorted(output.iterdir()) if path.is_file()},
        }
        write_json(output / "run.json", manifest)
        return {"status": quality["status"], "output": str(output), "record_count": len(records), "errors": errors}
    except Exception as error:
        write_json(output / "failure.json", {"status": "failed", "error": str(error), "traceback": traceback.format_exc()})
        raise


def main():
    parser = argparse.ArgumentParser(description="Performance Trend development baseline preview and comparison engine")
    parser.add_argument("--config", type=Path, default=Path(__file__).resolve().parents[2] / "config/project.local.json")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    discovery = commands.add_parser("discover")
    discovery.add_argument("--root", type=Path, required=True)
    preparation = commands.add_parser("prepare")
    preparation.add_argument("--catalog", type=Path)
    preparation.add_argument("--baseline", type=Path)
    preparation.add_argument("--run-id", required=True)
    comparison = commands.add_parser("compare")
    comparison.add_argument("--input-run", type=Path, action="append", required=True)
    comparison.add_argument("--run-id", required=True)
    comparison.add_argument("--view", choices=("monthly", "batch"), default="monthly")
    comparison.add_argument("--selection", type=Path)
    comparison.add_argument("--focus", type=Path)
    comparison.add_argument("--activity-policy", type=Path)
    comparison.add_argument("--top-n", type=int, default=10)
    presentation = commands.add_parser("preview")
    presentation.add_argument("--input-run", type=Path, required=True)
    presentation.add_argument("--comparison-run", type=Path, required=True)
    presentation.add_argument("--run-id", required=True)
    presentation.add_argument("--node", type=Path)
    presentation.add_argument("--artifact-runtime", type=Path)
    report = commands.add_parser("report")
    report.add_argument("--input-run", type=Path, required=True)
    report.add_argument("--comparison-run", type=Path, required=True)
    report.add_argument("--run-id", required=True)
    report.add_argument("--site", required=True)
    report.add_argument("--node", type=Path)
    report.add_argument("--artifact-runtime", type=Path)
    report.add_argument("--html-only", action="store_true")
    portal = commands.add_parser("portal")
    portal.add_argument("--input-run", type=Path, required=True)
    portal.add_argument("--comparison-run", type=Path, required=True)
    portal.add_argument("--run-id", required=True)
    customer = commands.add_parser("customer")
    customer.add_argument("--settings", type=Path, required=True)
    customer.add_argument("--run-id", required=True)
    customer.add_argument("--as-of", type=date.fromisoformat, required=True)
    arguments = parser.parse_args()
    if arguments.command == "doctor":
        import openpyxl
        result = {"package_version": __version__, "schema_version": SCHEMA_VERSION,
                  "stage": "offline_batch_trend", "python": sys.executable,
                  "openpyxl": openpyxl.__version__, "config_exists": arguments.config.is_file()}
        if arguments.config.is_file():
            config = read_json(arguments.config)
            result["selected_inputs"] = len(load_catalog(resolve_path(arguments.config.resolve().parent, config["catalog"])))
    elif arguments.command == "discover":
        result = {"selection": "not_modified", "candidates": [
            {"path": str(path.resolve()), "sha256": sha256(path.read_bytes())}
            for path in sorted(arguments.root.rglob("*.xlsx")) if not path.name.startswith("~$")
        ]}
    elif arguments.command == "preview":
        from .preview import preview
        result = preview(arguments.input_run, arguments.comparison_run, arguments.run_id,
                         arguments.node, arguments.artifact_runtime)
    elif arguments.command == "report":
        from .trend_report import trend_report
        result = trend_report(arguments.input_run, arguments.comparison_run, arguments.run_id,
                              arguments.site, arguments.node, arguments.artifact_runtime, html_only=arguments.html_only)
    elif arguments.command == "portal":
        from .trend_report import trend_portal
        result = trend_portal(arguments.input_run, arguments.comparison_run, arguments.run_id)
    elif arguments.command == "customer":
        from .customer_report import customer_report
        result = customer_report(arguments.settings, arguments.run_id, arguments.as_of)
    elif arguments.command == "compare":
        result = compare_runs(arguments.input_run, arguments.run_id, arguments.view,
                              arguments.selection, arguments.focus, arguments.activity_policy, arguments.top_n)
    else:
        result = prepare(arguments.config, arguments.catalog, arguments.run_id, arguments.baseline)
    print(json.dumps(result, ensure_ascii=False, indent=2))
