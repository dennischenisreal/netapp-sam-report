from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import traceback

from . import __version__
from .catalog import read_json, sha256
from .comparison import COMPARISON_VERSION, build_comparison, sample_key
from .pa_adapter import fingerprint
from .rankings import build_rankings


def save_json(path, content):
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load_accepted_run(root):
    root = Path(root).resolve()
    if (root / "failure.json").exists():
        raise ValueError("Failed/partial input run is not accepted")
    manifest_payload = (root / "run.json").read_bytes()
    manifest = json.loads(manifest_payload)
    if manifest.get("status") not in {"accepted", "accepted_with_documented_limitations"}:
        raise ValueError("Input run is not accepted")
    for relative, expected in manifest["outputs"].items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or sha256(path.read_bytes()) != expected:
            raise ValueError("Input run output hash mismatch or unsafe path")
    required = {"dataset.json", "source_notes.json", "batch_registry.json", "quality.json"}
    if not required.issubset(manifest["outputs"]):
        raise ValueError("Input run lacks required hashed preparation evidence")
    quality = read_json(root / "quality.json")
    if quality.get("error_count") != 0 or quality.get("status") != "accepted_with_documented_limitations":
        raise ValueError("Input quality gate not accepted")
    dataset = read_json(root / "dataset.json")
    if dataset.get("schema_version") != "1.0.0":
        raise ValueError("Unsupported canonical schema")
    notes = read_json(root / "source_notes.json")
    registry = read_json(root / "batch_registry.json")
    entries = {entry["entry_id"]: entry for entry in registry}
    records = dataset["records"]
    for record in records:
        entry_id = record["source"]["entry_id"]
        entry = entries[entry_id]
        if sample_key(record) != (entry["site"], entry["period"], entry["batch_id"], entry["revision"]):
            raise ValueError("Canonical sample identity differs from registry")
        if record["source"]["sha256"] != entry["expected_sha256"]:
            raise ValueError("Canonical SHA differs from registry")
        record["_source_contract_sha"] = fingerprint(notes[entry_id])
    return records, {"path": str(root), "run_manifest_sha256": sha256(manifest_payload),
                     "outputs": manifest["outputs"]}


def selection_records(records, path):
    if not path:
        return records
    document = read_json(path)
    if document.get("selection_version") != "1.0":
        raise ValueError("Unsupported selection version")
    selected = [sample_key(item) for item in document["samples"]]
    if not selected or len(selected) != len(set(selected)):
        raise ValueError("Selection must have unique explicit samples")
    if not set(selected).issubset({sample_key(record) for record in records}):
        raise ValueError("Selected sample not found")
    return [record for record in records if sample_key(record) in set(selected)]


def summary_markdown(comparison, rankings):
    totals = Counter(metric["status"] for row in comparison["observations"] for metric in row["metrics"].values())
    lines = ["# 第2步：比较引擎检查摘要", "", "模式：" + comparison["mode"],
             "", "这是数据与规则检查，不是HTML/Excel最终报表，也不是整月性能统计。",
             "", "| 指标比较状态 | 数量 |", "|---|---:|"]
    lines.extend(f"| {status} | {totals[status]} |" for status in (
        "baseline_only", "comparable", "descriptive_only", "not_comparable"
    ))
    reasons = Counter(reason for row in comparison["observations"] for metric in row["metrics"].values()
                      for reason in metric["reasons"] if metric["status"] == "not_comparable")
    lines.extend(["", "首月的“不可比”通常表示源N/A/缺列，并不意味着全部报告失败；有值的单期指标也不计算增长。",
                  "", "不可比原因计数（同一指标可有多个原因）：" + json.dumps(dict(reasons), ensure_ascii=False),
                  "", f"身份待评审候选：{len(comparison['identity_review_candidates'])}组；仅提示，不自动建立映射。"])
    lines.extend(["", "## 逐模块状态（指标单元数，不是设备数量）",
                  "| site | 登记月 | 批次 | 模块 | 单期 | 可比 | 仅描述 | 不可比 |",
                  "|---|---|---|---|---:|---:|---:|---:|"])
    for item in comparison["module_summary"]:
        counts = item["metric_status_counts"]
        lines.append("| " + " | ".join([item["site"], item["period"], (item.get("sample") or ["", "", "—"])[2], item["module"]] +
                                      [str(counts.get(status, 0)) for status in (
                                          "baseline_only", "comparable", "descriptive_only", "not_comparable"
                                      )]) + " |")
    lines.extend([
        "", "## 已实现的保护",
        "- 只有首期时不计算环比；起点为0时相对变化为空，绝对差仍保留。",
        "- 比例差为百分点；缺月留空，不插值；恢复后标明距上次有效采样。",
        "- 未再观测不是删除，新观测不是新建；云端无稳定映射不拼接。",
        "- 同月批次单独比较；同窗重跑、源复用、修订歧义不能冒充独立采样。",
        "- 单位/计算版本/阈值变化按受影响指标阻断；未知版本/窗口仅允许带限制的统计描述。",
        "- 不跨节点或句柄平均延迟，不做容量式预测，不宣称变化由优化造成。",
        "", "## 榜单与Review",
        f"- 每site/每集群 TOP{rankings['top_n']}；历史曾上榜全集、指定关注对象、正差值变化榜已生成。",
        "- 根卷不进入业务热点；卷延迟榜携带IOPS/吞吐上下文，低活动提示单列。",
        f"- 当前繁忙门槛配置：IOPS≥{rankings['activity_policy']['min_iops']} 或吞吐≥"
        f"{rankings['activity_policy']['min_throughput_mib_s']} MiB/s，延迟>"
        f"{rankings['activity_policy']['latency_ms']}ms；批准状态：{rankings['activity_policy']['approved']}。"
        "默认候选仅供评审，不是已采用的PA规则。",
        "- 未批准时“繁忙且高延迟”正式筛选关闭；批准后仍须负载与延迟有效窗对齐。",
        "- 候选数值可在第3步看效果后调整；本步不要求立刻批准。",
        "- FabricPool PUT/GET/GET_MULTIRANGE分开，云端延迟待校准、归属未确认。",
        "", "全量解释和来源见 comparison.json、rankings.json；首月没有真实升温结论。",
    ])
    return "\n".join(lines) + "\n"


def compare_runs(input_runs, run_id, view="monthly", selection=None, focus=None, policy=None, top_n=10):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", run_id):
        raise ValueError("Unsafe run_id")
    project = Path(__file__).resolve().parents[2]
    output = project / ".local" / "comparisons" / run_id
    output.mkdir(parents=True, exist_ok=False)
    try:
        records, inputs = [], []
        for root in input_runs:
            imported, evidence = load_accepted_run(root)
            records.extend(imported)
            inputs.append(evidence)
        records = selection_records(records, selection)
        comparison = build_comparison(records, view)
        rankings = build_rankings(records, comparison, top_n,
                                  read_json(focus)["objects"] if focus else None,
                                  read_json(policy) if policy else None)
        save_json(output / "comparison.json", comparison)
        save_json(output / "rankings.json", rankings)
        (output / "COMPARISON_SUMMARY.md").write_text(summary_markdown(comparison, rankings), encoding="utf-8")
        manifest = {"status": "accepted_with_documented_limitations", "package_version": __version__,
                    "comparison_version": COMPARISON_VERSION, "view": view,
                    "created_utc": datetime.now(timezone.utc).isoformat(), "input_runs": inputs,
                    "selected_samples": sorted({sample_key(record) for record in records}),
                    "options": {"top_n": top_n, "selection_sha256": sha256(Path(selection).read_bytes()) if selection else None,
                                "focus_sha256": sha256(Path(focus).read_bytes()) if focus else None,
                                "policy_sha256": sha256(Path(policy).read_bytes()) if policy else None},
                    "code_sha256": {path.name: sha256(path.read_bytes()) for path in sorted(
                        (project / "src/netapp_trend").glob("*.py"))},
                    "outputs": {path.name: sha256(path.read_bytes()) for path in sorted(output.iterdir()) if path.is_file()}}
        save_json(output / "run.json", manifest)
        return {"status": manifest["status"], "mode": comparison["mode"], "output": str(output),
                "object_observations": len(comparison["observations"]),
                "ranking_groups": len(rankings["groups"])}
    except Exception as error:
        save_json(output / "failure.json", {"status": "failed", "error": str(error), "traceback": traceback.format_exc()})
        raise
