from collections import Counter, defaultdict
from datetime import datetime, timezone
import html
import math
from pathlib import Path
import re
import subprocess

from openpyxl import load_workbook

from .catalog import read_json, sha256
from .comparison import ACTIVE_TABLES, object_key, sample_key
from .comparison_io import load_accepted_run, save_json
from .preview import accepted_comparison, html_document
from .preview_model import SECTIONS, display_name


STATUS = {"baseline_only": "基线", "comparable": "可比",
          "descriptive_only": "仅描述", "not_comparable": "不可比"}


def build_site(records, result, rankings, registry, site):
    records = [row for row in records if row["site"] == site and row["object_type"] in ACTIVE_TABLES]
    sources = {(tuple(sample_key(row)), *object_key(row)[1:]): row for row in records}
    registry = {entry["entry_id"]: entry for entry in registry}
    by_batch = defaultdict(list)
    for record in records:
        by_batch[sample_key(record)].append(record)
    batches = []
    for sample, rows in by_batch.items():
        starts = [row["window"]["start"] for row in rows if row["window"]["start"]]
        ends = [row["window"]["end"] for row in rows if row["window"]["end"]]
        source = registry[rows[0]["source"]["entry_id"]]
        batches.append({"sample": list(sample), "starts": sorted({start[:10] for start in starts}),
                        "start": min(starts, default=None), "end": max(ends, default=None),
                        "file": Path(source["resolved_path"]).name, "sha": source["expected_sha256"], "entry": source["entry_id"],
                        "counts": dict(Counter(row["object_type"] for row in rows))})
    batches.sort(key=lambda batch: (batch["start"] or "", batch["sample"][2]))
    if not batches:
        raise ValueError(f"{site} has no admitted PA batches")
    ordinal = {tuple(batch["sample"]): index for index, batch in enumerate(batches)}
    groups = {}
    metrics = defaultdict(dict)
    for row in result["observations"]:
        if row["site"] != site or not row["sample"]:
            continue
        kind, identity, command = (row[key] for key in ("object_type", "object_id", "command"))
        key = (kind, identity, command)
        index = ordinal[tuple(row["sample"])]
        current = sources.get((tuple(row["sample"]), *key))
        series = groups.setdefault(key, {"module": kind, "id": identity, "command": command,
                                         "points": [None] * len(batches)})
        if current is not None:
            values = current["source_values"]
            series.update(name=display_name(current), cluster=values.get("集群") or "",
                          svm=values.get("SVM") or "", parent=current["parent_id"])
        source_values = current["source_values"] if current else {}
        series["points"][index] = {
            "state": row["state"], "ref": row["current_source"], "metrics": row["metrics"],
            "role": (source_values.get("ASUP 物理 Role") or source_values.get("ASUP Role")
                     or source_values.get("端口用途（Role）")),
            "purpose": source_values.get("端口用途"),
            "hotspot": current["business_hotspot_eligible"] if current else False,
            "minutes": {name: metric["valid_minutes"] for name, metric in current["metrics"].items()} if current else {},
        }
        if current is not None:
            series["points"][index]["display"] = {key: series[key] for key in ("name", "cluster", "svm", "parent")}
            series["points"][index]["assessment"] = source_values.get("观察结论")
        for name, metric in row["metrics"].items():
            source_metric = current["metrics"].get(name) if current else None
            if source_metric:
                metrics[kind][name] = {"label": source_metric["source_header"], "unit": metric["unit"]}
    latest = batches[-1]["sample"]
    latest_groups = [group for group in rankings["groups"] if group["site"] == site and
                     group["latest_received_sample"] == latest]
    top_membership = {"/".join((group["object_type"], group["metric"], group["command"], group["cluster"] or "")):
                      group["top_membership"] for group in latest_groups}
    return {"site": site, "batches": batches, "modules": {key: value[0] for key, value in SECTIONS.items()},
            "metricInfo": metrics, "objects": list(groups.values()), "status": STATUS,
            "identityCandidates": [row for row in result["identity_review_candidates"] if row["site"] == site],
            "topMembership": top_membership}


def excel_tables(model):
    batches = model["batches"]
    scope = model["modules"]
    latest = batches[-1]["sample"][2]
    summary = []
    evidence = []
    for i, batch in enumerate(batches):
        evidence.append([batch["sample"][2], batch["sample"][1], batch["sample"][3],
                         batch["start"], batch["end"], "、".join(batch["starts"]), batch["file"], batch["sha"], batch["entry"]])
        for module, label in scope.items():
            points = [series["points"][i] for series in model["objects"] if series["module"] == module]
            counts = Counter(metric["status"] for point in points for metric in point["metrics"].values())
            summary.append([batch["sample"][2], label, batch["counts"].get(module, 0),
                            sum(point["state"] == "object_not_observed" and
                                any(prior["ref"] for prior in series["points"][:i])
                                for series in model["objects"] if series["module"] == module
                                for point in [series["points"][i]]),
                            *[counts[status] for status in STATUS]])
    tables = [{"name": "总览", "note": f"{len(batches)} 个独立批次，最新批次 {latest}。差异仅反映源请求窗口。本报告不外推。",
               "headers": ["批次","专题","已观测对象","本批未观测对象","基线指标","可比指标","仅描述指标","不可比指标"],
               "rows": summary}]
    for module, label in scope.items():
        rows = []
        for batch_index, batch in enumerate(batches):
            for series in model["objects"]:
                if series["module"] != module:
                    continue
                point = series["points"][batch_index]
                ref = point["ref"] or {}
                for name, metric in point["metrics"].items():
                    previous_window = metric["previous_window"] or {}
                    previous_source = metric["previous_source"] or {}
                    window = ref.get("window", {})
                    source = ref.get("source", {})
                    interval = metric["interval"] or {}
                    unit = metric["unit"]
                    rows.append([batch["sample"][2], series["cluster"], series["name"],
                                 model["metricInfo"][module][name]["label"], unit, metric["current"],
                                 metric["previous"], metric["percentage_point_change"] if unit == "ratio" else metric["absolute_change"],
                                 metric["relative_change"], STATUS[metric["status"]], interval.get("elapsed_days"),
                                 window.get("start"), window.get("end"), previous_window.get("start"), previous_window.get("end"),
                                 point["minutes"].get(name), "、".join(metric["reasons"]), metric["relative_missing_reason"],
                                 point["purpose"], point["role"], series["command"], series["id"], series["parent"],
                                 source.get("entry_id"), source.get("sheet"), source.get("row"),
                                 previous_source.get("entry_id"), previous_source.get("sheet"), previous_source.get("row")])
        tables.append({"name": label, "note": "数值使用源单位。ratio 为比例小数，绝对差用百分点。空值表示缺测或差值受限。",
                       "headers": ["批次","集群","对象","指标","单位","当前值","上次有效值","绝对差或百分点","相对变化",
                                   "比较资格","间隔天数","请求开始","请求结束","上次请求开始","上次请求结束","有效分钟",
                                   "原因码","相对差缺失原因","端口用途","物理 Role","云命令","对象 ID","父大卷 ID",
                                   "本次来源","本次源页","本次源行","上次来源","上次源页","上次源行"], "rows": rows})
    tables.append({"name": "批次证据", "note": "首末时间概括本批各对象请求窗。各对象实际窗口见专题页。",
                   "headers": ["批次","登记月","修订","最早开始","最晚结束","实际采样日期","PA 源文件","来源 SHA-256","来源登记 ID"],
                   "rows": evidence})
    return tables


def verify_workbook(path, tables):
    workbook = load_workbook(path, read_only=True, data_only=True)
    checked = 0
    try:
        if workbook.sheetnames != [table["name"] for table in tables]:
            raise ValueError("Saved worksheet names differ from trend model")
        for table in tables:
            width = len(table["headers"])
            stored = workbook[table["name"]].iter_rows(min_row=6, max_row=6 + len(table["rows"]),
                                                       min_col=2, max_col=width + 1, values_only=True)
            for expected, actual in zip([table["headers"], *table["rows"]], stored, strict=True):
                for value, saved in zip(expected, actual, strict=True):
                    if isinstance(saved, datetime) and isinstance(value, str):
                        value = datetime.fromisoformat(value).replace(tzinfo=None)
                    equal = (math.isclose(saved, value, rel_tol=1e-13, abs_tol=1e-13)
                             if isinstance(value, (float, int)) and isinstance(saved, (float, int))
                             else saved == value or saved is None and value == "")
                    if not equal:
                        raise ValueError(f"Saved cell differs from trend model in {table['name']}: {value!r} / {saved!r}")
                    checked += 1
    finally:
        workbook.close()
    return checked


def load_trend_inputs(input_run, comparison_run):
    records, evidence = load_accepted_run(input_run)
    comparison, rankings, compare_evidence = accepted_comparison(comparison_run, evidence)
    if comparison["view"] != "batch":
        raise ValueError("Trend presentation requires an accepted batch view")
    selected = {tuple(row["sample"]) for row in comparison["observations"] if row["sample"]}
    records = [row for row in records if sample_key(row) in selected]
    registry = read_json(Path(input_run) / "batch_registry.json")
    return records, comparison, rankings, registry, evidence, compare_evidence


def portal_home(sites, css):
    cards = []
    for item in sites:
        first, latest = item["first"], item["latest"]
        counts = latest["counts"]
        mode = "跨批趋势" if item["batches"] > 1 else "单批基线"
        fields = [("nodes", "节点"), ("volumes", "逻辑卷"), ("network_ports", "网络端口"), ("fg_groups", "FG 大卷")]
        metrics = "".join(f"<div><dt>{label}</dt><dd>{counts.get(key, 0)}</dd></div>" for key, label in fields)
        dates = "、".join(latest["starts"]) or "采样日期缺失"
        initial = ("<p>首批采样 " + html.escape("、".join(first["starts"])) + "</p>") if item["batches"] > 1 else ""
        cards.append(
            f'<article class="card site-card"><div class="site-heading"><h2>{html.escape(item["site"])}</h2>'
            f'<span class="tag">{mode} · {item["batches"]} 批</span></div><div class="site-dates">'
            f'{initial}<p>最近采样 {html.escape(dates)}</p></div><dl>{metrics}</dl>'
            f'<a class="site-link" href="{item["file"]}">查看站点报告<span aria-hidden="true"> ›</span></a></article>'
        )
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'">'
        f'<title>PA 性能趋势报告</title><style>{css}</style></head><body>'
        '<header><p>NetApp ONTAP Performance Archive</p><h1>PA 性能趋势报告</h1></header>'
        '<main><div class="portal-heading"><h2>选择站点</h2>'
        '<p class="muted">各站点按实际采样时间和频次独立更新。有一批时显示基线，新增批次后可查看变化。</p>'
        f'</div><div class="site-grid">{"".join(cards)}</div></main></body></html>'
    )


def trend_portal(input_run, comparison_run, run_id):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", run_id):
        raise ValueError("Unsafe run_id")
    project = Path(__file__).resolve().parents[2]
    records, comparison, rankings, registry, evidence, compare_evidence = load_trend_inputs(input_run, comparison_run)
    all_sites = {row["site"] for row in records}
    sites = list(dict.fromkeys(entry["site"] for entry in registry if entry["site"] in all_sites))
    output = project / "outputs" / run_id
    review = project / ".local" / "trend-reports" / run_id
    output.mkdir(parents=True, exist_ok=False)
    review.mkdir(parents=True, exist_ok=False)
    try:
        css = (project / "assets/trend.css").read_text(encoding="utf-8")
        javascript = (project / "assets/trend.js").read_text(encoding="utf-8")
        site_links = [{"site": site, "file": "site-" + sha256(site.encode("utf-8"))[:10] + ".html"}
                      for site in sites]
        cards = []
        for link in site_links:
            site, filename = link["site"], link["file"]
            model = build_site(records, comparison, rankings, registry, site)
            model["home"] = "index.html"
            model["siteLinks"] = site_links
            (output / filename).write_text(html_document(model, css, javascript, site + " PA 性能趋势"), encoding="utf-8")
            cards.append({"site": site, "file": filename, "batches": len(model["batches"]),
                          "first": model["batches"][0], "latest": model["batches"][-1]})
        (output / "index.html").write_text(portal_home(cards, css), encoding="utf-8")
        manifest = {"status": "generated_pending_visual_review", "input": evidence, "comparison": compare_evidence,
                    "sites": cards, "outputs": {path.name: sha256(path.read_bytes()) for path in sorted(output.iterdir())},
                    "created_utc": datetime.now(timezone.utc).isoformat()}
        save_json(review / "run.json", manifest)
        return {"index": str(output / "index.html"), "sites": len(cards)}
    except Exception as error:
        save_json(review / "failure.json", {"error": str(error)})
        raise


def trend_report(input_run, comparison_run, run_id, site, node, artifact_runtime, *, html_only=False):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", run_id):
        raise ValueError("Unsafe run_id")
    project = Path(__file__).resolve().parents[2]
    records, comparison, rankings, registry, evidence, compare_evidence = load_trend_inputs(input_run, comparison_run)
    if not html_only and (not node or not artifact_runtime or not Path(node).is_file() or
                          not (Path(artifact_runtime) / "node_modules").is_dir()):
        raise ValueError("Select the bundled Node and Artifact Tool runtime")
    model = build_site(records, comparison, rankings, registry, site)
    if len(model["batches"]) < 2:
        raise ValueError(f"{site} requires two admitted batches for a standalone trend report. Use the portal for baselines.")
    output = project / "outputs" / run_id
    review = project / ".local" / "trend-reports" / run_id
    output.mkdir(parents=True, exist_ok=False)
    try:
        review.mkdir(parents=True, exist_ok=False)
        css = (project / "assets/trend.css").read_text(encoding="utf-8")
        javascript = (project / "assets/trend.js").read_text(encoding="utf-8")
        page = output / "index.html"
        page.write_text(html_document(model, css, javascript, site + " PA 性能趋势"), encoding="utf-8")
        manifest = {"status": "generated_pending_visual_review", "site": site, "batches": len(model["batches"]),
                    "input": evidence, "comparison": compare_evidence,
                    "outputs": {page.name: sha256(page.read_bytes())},
                    "created_utc": datetime.now(timezone.utc).isoformat()}
        if not html_only:
            tables = excel_tables(model)
            model_path = review / "workbook-model.json"
            save_json(model_path, {"site": site, "tables": tables})
            staged_workbook = review / "PA性能趋势.xlsx"
            workbook = output / staged_workbook.name
            with (review / "artifact.log").open("w", encoding="utf-8") as log:
                subprocess.run([str(node), str(project / "tools/build_trend_workbook.mjs"), str(model_path),
                                str(staged_workbook), str(review), str(artifact_runtime)], check=True,
                               stdout=log, stderr=subprocess.STDOUT)
            manifest["checked_workbook_cells"] = verify_workbook(staged_workbook, tables)
            staged_workbook.replace(workbook)
            manifest["outputs"][workbook.name] = sha256(workbook.read_bytes())
        save_json(review / "run.json", manifest)
        return {"output": str(output), **manifest}
    except Exception as error:
        save_json(review / "failure.json", {"error": str(error)})
        raise
