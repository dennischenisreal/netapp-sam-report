import html
import json
from datetime import timedelta
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import quote

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .catalog import read_json, resolve_path, sha256
from .comparison_io import compare_runs, save_json
from .customer_capacity import capacity_body
from .customer_delivery import delivery_archive, snapshot_sam
from .customer_inventory import add_hardware_sheets, build_inventory, hardware_panel, hardware_reference, reconcile_inventory_html
from .preview import html_document
from .trend_report import STATUS, build_site, load_trend_inputs, verify_workbook


CHAPTERS = {
    "capacity": ("容量趋势", "容量趋势分析报告"),
    "performance": ("性能趋势", "PA性能趋势"),
    "inventory": ("设备盘点", "设备盘点分析报告"),
    "case": ("Case 分析", "Case分析报告"),
}
PA_METRICS = {
    "nodes": ("cpu_mean", "cpu_interval_p95", "iops_mean", "throughput_mean", "latency_mean"),
    "volumes": ("iops_mean", "throughput_mean", "latency_mean", "latency_interval_p95"),
    "network_ports": ("combined_utilization_mean", "rx_utilization_mean", "tx_utilization_mean", "rx_errors_increment", "tx_errors_increment"),
    "fg_groups": ("iops_mean", "iops_cv", "hottest_iops_share", "skew_minutes"),
    "fg_members": ("iops_mean", "throughput_mean", "latency_mean"),
    "fg_nodes": ("iops_normalized", "throughput_normalized", "member_count"),
    "fabricpool": ("throughput_mean", "iops_mean", "latency_mean"),
}
ESC = html.escape
CHART_SHA256 = "1156429a16a38cb8604dcc6518c19406d4226142d908f8edd2e3531443c54d19"


def sam_reports(code, source_root, output_root, as_of, names, project, year_evidence=None):
    # Run the SAM engine in its own import scope with its maintained Python modules.
    job = """
import hashlib, json, sys, warnings
from datetime import date
from pathlib import Path
code, source, output, as_of, sites, project, year_evidence = sys.argv[1:]
sys.path.insert(0, code)
sys.path.insert(0, project)
from src.netapp_trend.customer_capacity import capacity_model, capacity_sheets
from src.netapp_trend.customer_delivery import stage_sam_years
from generate_capacity_report import extract_data, create_excel_report
from generate_case_report import generate_case_report
from generate_device_report import generate_device_report
from report_dates import select_report_files, parse_report_period
warnings.filterwarnings("error", message="报告日期或文件无法读取.*", category=UserWarning)
if year_evidence:
    evidence = json.loads(Path(year_evidence).read_text(encoding="utf-8"))
    stage_sam_years(Path(source), evidence["inventory"], evidence["reviewed_years"], parse_report_period)

as_of = date.fromisoformat(as_of)
contracts = {
    "capacity": (("Controller Capacity", "Volume List"), None, {}),
    "inventory": (("Controller Report",), generate_device_report, {"as_of": as_of}),
    "case": (("硬件case", "软件case"), generate_case_report, {"case_year": as_of.year}),
}
result = {}
for name in json.loads(sites):
    folder = Path(source) / name
    target = Path(output) / name
    target.mkdir(parents=True)
    result[name] = {}
    for section, (sheets, generator, options) in contracts.items():
        selected = select_report_files(folder, sheets)
        if section == "capacity" and selected:
            controllers, volumes, months, lookup = extract_data(folder)
            model = capacity_model(controllers, volumes, months)
            workbook = create_excel_report(controllers, volumes, months, lookup, str(target), name)
            capacity_sheets(workbook, model)
            Path(target, "capacity.json").write_text(json.dumps(model, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        elif generator:
            generator(str(folder), str(target), **options)
        periods = []
        for label, path in selected.items():
            year, month, day = parse_report_period(path)
            # Missing day remains month precision. The filename being generated today is not sampling evidence.
            display = f"{year:04d}-{month:02d}" if year else label
            if day:
                display += f"-{day:02d}" if year else f"{day}日"
            periods.append({"label": display, "file": Path(path).name,
                            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()})
        result[name][section] = periods if section == "capacity" else periods[-1:]
Path(output, "sources.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
"""
    subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", job, str(code), str(source_root),
                    str(output_root), as_of.isoformat(), json.dumps(names, ensure_ascii=False), str(project),
                    str(year_evidence) if year_evidence else ""], check=True,
                   stdout=subprocess.DEVNULL)
    return read_json(output_root / "sources.json")


def pa_sheets(model):
    batches = model["batches"]
    summary = [[batch["sample"][2], batch["start"], batch["end"], *(
        batch["counts"].get(module, 0) for module in model["modules"])] for batch in batches]
    tables = [{"name": "总览", "note": "对象覆盖按实际批次登记。专题表包含核心指标和对应来源。",
               "headers": ["批次", "最早开始", "最晚结束", *model["modules"].values()], "rows": summary}]
    for module, title in model["modules"].items():
        keys = [key for key in PA_METRICS[module] if key in model["metricInfo"].get(module, {})]
        headers = ["批次", "集群", "对象", "SVM", "请求开始", "请求结束", "源表", "源行", "对象 ID"]
        formats = {}
        for key in keys:
            spec = model["metricInfo"][module][key]
            label = spec["label"]
            ratio = spec["unit"] == "ratio"
            number_format = "0.00%" if ratio else "#,##0" if spec["unit"] in {"ops/s", "count"} else "#,##0.00"
            fields = [label + " 本批", label + " 上批有效", label + (" 差值(pp)" if ratio else " 差值"), label + " 资格"]
            formats.update(zip(fields[:3], [number_format, number_format, "0.00" if ratio else number_format]))
            headers.extend(fields)
        rows = []
        for index, batch in enumerate(batches):
            for obj in model["objects"]:
                if obj["module"] != module:
                    continue
                point = obj["points"][index]
                ref = point["ref"]
                if not ref:
                    continue
                display = point.get("display") or obj
                row = [batch["sample"][2], display["cluster"], display["name"], display["svm"],
                       ref["window"]["start"], ref["window"]["end"], ref["source"]["sheet"], ref["source"]["row"], obj["id"]]
                for key in keys:
                    metric = point["metrics"].get(key, {})
                    row.extend([metric.get("current"), metric.get("previous"),
                                metric.get("percentage_point_change" if metric.get("unit") == "ratio" else "absolute_change"),
                                STATUS.get(metric.get("status"))])
                rows.append(row)
        tables.append({"name": title, "note": "空值表示缺测或受限。完整指标、缺测原因和前批来源见同站 HTML。",
                       "headers": headers, "rows": rows, "formats": formats})
    tables.append({"name": "批次证据", "note": "时区 UTC+08:00。请求时间按对象各自窗口记录。",
                   "headers": ["批次", "登记月", "修订", "最早开始", "最晚结束", "PA 源文件", "来源 SHA-256"],
                   "rows": [[b["sample"][2], b["sample"][1], b["sample"][3], b["start"], b["end"], b["file"], b["sha"]]
                            for b in batches]})
    return tables


def chapter_navigation(site, current, sites):
    links = []
    for key, (title, _) in CHAPTERS.items():
        style = ' aria-current="page"' if key == current else ""
        links.append(f'<a href="{key}.html"{style}>{title}</a>')
    workbook = site["chapters"].get(current, {}).get("workbook")
    download = (f'<a class="download" href="{quote(workbook)}" download="{ESC(workbook)}" '
                'aria-label="下载 Excel">Excel <span aria-hidden="true">↓</span></a>') if workbook else ""
    options = []
    for item in sites:
        name = item["site"] + ("" if current in item["chapters"] else "（待补）")
        selected = " selected" if item is site else ""
        options.append(f'<option value="../{item["folder"]}/{current}.html"{selected}>{ESC(name)}</option>')
    picker = '<label class="customer-site-picker">切换站点<select data-customer-site>' + "".join(options) + '</select></label>'
    return (f'<nav class="customer-nav" aria-label="客户报告章节">{picker}'
            f'<div class="customer-chapter-tabs">{"".join(links)}</div><div class="customer-nav-secondary">'
            f'<a href="../index.html">报告首页</a>{download}</div></nav>')


def workbook_filename(site, key, sample, as_of):
    def filename_part(value):
        return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", value).strip(" .")

    period = filename_part(sample)
    return f"{filename_part(site)}_{CHAPTERS[key][0].replace(' ', '')}_采样{period}_报告{as_of.isoformat()}.xlsx"


def chapter_hero(site, current, label):
    return (f'<header><p>NetApp ONTAP</p><h1>{ESC(site)} {CHAPTERS[current][0]}</h1>'
            f'<p>{ESC(label)}</p></header>')


def customer_document(site, current, nav, hero, body, scripts):
    return ('<!doctype html><html lang="zh-CN" class="customer customer-sam"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{ESC(site)} {CHAPTERS[current][0]}</title><link rel="stylesheet" href="../assets/customer.css">'
            '</head><body>' + nav + hero + body +
            "".join(f'<script src="../assets/{script}"></script>' for script in scripts) + "</body></html>")


def customer_index(sites, stylesheet, as_of):
    cards = []
    for item in sites:
        links = []
        for key, (label, _) in CHAPTERS.items():
            meta = item["chapters"].get(key)
            style = "" if meta else " is-unavailable"
            detail = ESC(meta["label"]) if meta else "暂无有效输入"
            links.append(f'<li><a class="directory-chapter{style}" href="{item["folder"]}/{key}.html">'
                         f'<strong>{label}</strong><span>{detail}</span><b aria-hidden="true">›</b></a></li>')
        available = len(item["chapters"])
        status = "is-partial" if available < len(CHAPTERS) else ""
        count = item.get("storage_clusters")
        pairs = item.get("storage_pairs")
        scope = f"共 {count} 个集群" if count is not None else "集群数待确认"
        scope += f"（{pairs} 套存储）" if pairs is not None else "（存储套数待确认）"
        if item.get("unpaired") and pairs is not None:
            scope += f" · {item['unpaired']} 台未成对"
        cards.append(f'<article class="customer-site" id="{item["folder"]}"><div class="directory-card-heading">'
                     f'<h3>{ESC(item["site"])} <small>{scope}</small></h3>'
                     f'<span class="{status}">{available} / {len(CHAPTERS)} 章可用</span></div>'
                     f'<ul class="directory-chapters">{"".join(links)}</ul></article>')
    return ('<!doctype html><html lang="zh-CN" class="customer"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>NetApp 客户趋势报告</title>'
            f'<style>{stylesheet}</style></head><body class="customer-index"><header><p>NetApp ONTAP</p>'
            f'<h1>客户趋势报告</h1><p>报告基准日 <time datetime="{as_of.isoformat()}">{as_of.isoformat()}</time></p></header><main>'
            f'<div class="directory-heading"><div><h2>站点报告目录</h2><p>按站点进入章节，采样时间随章节显示。</p></div>'
            f'<span>{len(sites)} 个站点 · {sum(len(item["chapters"]) for item in sites)} 个可用章节</span></div>'
            f'<div class="site-directory">{"".join(cards)}</div></main></body></html>')


def pa_excel(model, target, review, project, node, runtime):
    tables = pa_sheets(model)
    work = review / "workbook-model.json"
    save_json(work, {"site": model["site"], "tables": tables, "customer": True})
    staged = review / "performance.xlsx"
    if node and runtime:
        with (review / "workbook.log").open("w", encoding="utf-8") as log:
            subprocess.run([str(node), str(project / "tools/build_trend_workbook.mjs"), str(work),
                            str(staged), str(review), str(runtime)], check=True, stdout=log, stderr=subprocess.STDOUT)
    else:
        workbook = Workbook()
        workbook.remove(workbook.active)
        for table in tables:
            sheet = workbook.create_sheet(table["name"])
            sheet.sheet_view.showGridLines = False
            sheet["B2"] = f'{model["site"]}｜{table["name"]}'
            sheet["B2"].font = Font(name="微软雅黑", size=14, bold=True, color="19304D")
            sheet["B4"] = table["note"]
            for column, label in enumerate(table["headers"], 2):
                cell = sheet.cell(6, column, label)
                cell.font = Font(name="微软雅黑", color="FFFFFF", bold=True)
                cell.fill = PatternFill("solid", fgColor="245596")
                sheet.column_dimensions[get_column_letter(column)].width = 24
            for row_index, row in enumerate(table["rows"], 7):
                for column, value in enumerate(row, 2):
                    cell = sheet.cell(row_index, column, value)
                    if isinstance(value, str):
                        cell.data_type = "s"
                    number_format = table.get("formats", {}).get(table["headers"][column - 2])
                    if number_format:
                        cell.number_format = number_format
            sheet.freeze_panes = "B7"
            sheet.auto_filter.ref = f"B6:{get_column_letter(len(table['headers']) + 1)}{sheet.max_row}"
        workbook.save(staged)
        workbook.close()
    checked = verify_workbook(staged, tables)
    staged.replace(target)
    return checked


def customer_report(config_path, run_id, as_of):
    from .cli import prepare
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", run_id):
        raise ValueError("Unsafe run ID")
    project = Path(__file__).resolve().parents[2]
    config_path = Path(config_path).resolve()
    config = read_json(config_path)
    get_path = lambda key: resolve_path(config_path.parent, config[key])
    if bool(config.get("node")) != bool(config.get("artifact_runtime")):
        raise ValueError("Configure node and artifact_runtime together")
    output = project / "outputs" / run_id
    review = project / ".local" / "customer-reports" / run_id
    output.mkdir(parents=True, exist_ok=False)
    review.mkdir(parents=True, exist_ok=False)
    try:
        chart_root = get_path("echarts_package")
        chart = chart_root / "dist" / "echarts.min.js"
        if sha256(chart.read_bytes()) != CHART_SHA256:
            raise ValueError("Apache ECharts 5.4.3 distribution checksum mismatch")
        assets = output / "assets"
        assets.mkdir()
        for source in (chart, chart_root / "LICENSE", chart_root / "NOTICE"):
            shutil.copy2(source, assets / source.name)
        prepared = prepare(get_path("pa_project_config"), get_path("pa_catalog"), run_id)
        compared = compare_runs([prepared["output"]], run_id, view="batch")
        records, comparison, rankings, registry, _, _ = load_trend_inputs(prepared["output"], compared["output"])
        pa_sites = {row["site"] for row in records}
        sam_root = get_path("sam_root")
        mappings = config["sites"]
        expected_pa_sites = {item["pa"] for item in mappings if item.get("pa")}
        if pa_sites != expected_pa_sites:
            raise ValueError(f"PA site selection and customer site mapping differ: {pa_sites ^ expected_pa_sites}")
        sam_names = [item["sam"] for item in mappings if item.get("sam")]
        if len(sam_names) != len(set(sam_names)) or len(expected_pa_sites) != sum(bool(item.get("pa")) for item in mappings):
            raise ValueError("Duplicate SAM or PA sites in customer mapping")
        sam_output = review / "sam"
        sam_root, original_sam_root = review / "sam-inputs", sam_root
        snapshot = snapshot_sam(original_sam_root, sam_root, sam_names)
        reviewed_years = read_json(get_path("sam_reviewed_years")) if config.get("sam_reviewed_years") else {}
        year_evidence = review / "sam-inputs.json"
        save_json(year_evidence, {"root": str(original_sam_root), "inventory": snapshot, "reviewed_years": reviewed_years})
        sam_sources = sam_reports(get_path("sam_code"), sam_root, sam_output, as_of, sam_names, project, year_evidence)
        knowledge = get_path("hardware_eos_reference") if config.get("hardware_eos_reference") else None
        reference = hardware_reference(knowledge)
        inventory_models = {}
        for filename in ("customer.css", "customer_ui.js", "customer_capacity.js"):
            shutil.copy2(project / "assets" / filename, assets / filename)
        css = (project / "assets/customer.css").read_text(encoding="utf-8")
        pa_css = (project / "assets/trend.css").read_text(encoding="utf-8") + css
        script = "\n".join((project / "assets" / filename).read_text(encoding="utf-8")
                           for filename in ("customer_ui.js", "customer_charts.js", "trend.js"))
        entries, pa_models = [], {}
        for item in mappings:
            chapters = {}
            name = item["site"]
            site = {"site": name, "folder": "site-" + sha256(name.encode("utf-8"))[:10], "chapters": chapters}
            folder = output / site["folder"]
            folder.mkdir()
            for key, (_, suffix) in CHAPTERS.items():
                if key == "performance" or not item.get("sam"):
                    continue
                sam = item["sam"]
                stem = sam_output / sam / (sam + suffix)
                pair = [stem.with_suffix(".xlsx"), sam_output / sam / "capacity.json" if key == "capacity"
                        else stem.with_suffix(".html")]
                if not any(path.is_file() for path in pair):
                    continue
                if not all(path.is_file() for path in pair):
                    raise ValueError(f"Incomplete SAM export: {name}/{key}")
                sources = sam_sources[sam][key]
                sample = sources[-1]["label"] if sources else "日期待确认"
                label = sample
                if key == "capacity" and len(sources)>1:
                    label = sources[0]["label"] + " 至 " + label
                if key == "case":
                    label = f"{as_of.year} 年 Case（SAM 采样 {label}）"
                chapters[key] = {"label": label, "sources": sources,
                                 "workbook": workbook_filename(name, key, sample, as_of)}
                if key == "inventory":
                    model = build_inventory(sam_root / sam / sources[-1]["file"], reference, as_of)
                    inventory_models[name] = model
                    site.update(storage_clusters=model["cluster_count"], storage_pairs=model["pair_count"],
                                unpaired=model["unpaired"])
            if item.get("pa"):
                model = build_site(records, comparison, rankings, registry, item["pa"])
                pa_models[name] = model
                batches = model["batches"]
                last_dates = batches[-1]["starts"]
                sample = (last_dates[0] + ("至" + last_dates[-1] if len(last_dates) > 1 else "")) if last_dates else "日期待确认"
                chapters["performance"] = {"label": f"{len(batches)} 批 · 最近采样 {sample}",
                                           "sources": batches,
                                           "workbook": workbook_filename(name, "performance", sample, as_of)}
            entries.append(site)
        for site, item in zip(entries, mappings, strict=True):
            name, chapters = site["site"], site["chapters"]
            folder = output / site["folder"]
            for key, (_, suffix) in CHAPTERS.items():
                nav = chapter_navigation(site, key, entries)
                if key not in chapters:
                    hero = chapter_hero(name, key, "本章待补")
                    body = ('<main class="customer-main"><section class="customer-panel">'
                            '<h2>暂无有效输入</h2><p>可以用上方站点下拉框查看其他站点的同一章节。</p>'
                            '</section></main>')
                    page = customer_document(name, key, nav, hero, body, ("customer_ui.js",))
                elif key == "performance":
                    model = pa_models[name]
                    model.update(site=name, customerNavigation=True)
                    page = html_document(model, pa_css, script, name + " 性能趋势", compressed=True)
                    page = page.replace('<html lang="zh-CN">', '<html lang="zh-CN" class="customer customer-pa">', 1)
                    page = page.replace('<div id="app">', nav + '<div id="app">', 1)
                    shell = chapter_hero(name, key, chapters[key]["label"])
                    page = page.replace('<div id="app"></div>', '<div id="app">' + shell +
                                        '<main><p id="pa-loading" role="status">正在加载性能趋势…</p></main></div>', 1)
                    page = page.replace("script-src 'unsafe-inline';", "script-src 'self' file: 'unsafe-inline';", 1)
                    page = page.replace('<script id="report-data"', '<script src="../assets/echarts.min.js"></script><script id="report-data"', 1)
                elif key == "capacity":
                    source = sam_output / item["sam"]
                    hero = chapter_hero(name, key, chapters[key]["label"])
                    body = capacity_body(read_json(source / "capacity.json"))
                    page = customer_document(name, key, nav, hero, body,
                                             ("echarts.min.js", "customer_ui.js", "customer_capacity.js"))
                    shutil.copy2(source / (item["sam"] + suffix + ".xlsx"), folder / chapters[key]["workbook"])
                else:
                    stem = sam_output / item["sam"] / (item["sam"] + suffix)
                    page = stem.with_suffix(".html").read_text(encoding="utf-8")
                    page, scripts = re.subn(r'<script\s+src=["\']https://[^"\']*echarts[^"\']*["\']\s*></script>',
                                             '<script src="../assets/echarts.min.js"></script>', page, flags=re.I)
                    if scripts != 1:
                        raise ValueError(f"Expected one ECharts library in {stem.name}")
                    page = re.sub(r'<html\b([^>]*)>', r'<html\1 class="customer customer-sam">', page, count=1, flags=re.I)
                    hero = chapter_hero(name, key, chapters[key]["label"])
                    page = re.sub(r'<h1\b[^>]*>.*?</h1>', '', page, count=1, flags=re.I | re.S)
                    if key == "inventory":
                        rows = inventory_models[name]["rows"]
                        page = reconcile_inventory_html(page, rows)
                        panel = hardware_panel(rows, chapters[key]["sources"][-1]["file"],
                                               knowledge.name if knowledge else None, as_of, as_of + timedelta(days=365))
                        page = re.sub(r'<div class="summary-item">\s*<div class="number caution">\d+</div>\s*'
                                      r'<div class="label">硬件EOS 1年内到期</div>\s*</div>', "", page, count=1)
                        page = page.replace('<div class="summary-box">', panel + '<div class="summary-box">', 1)
                    page = page.replace("</head>", '<link rel="stylesheet" href="../assets/customer.css"></head>', 1)
                    page = re.sub(r'(<body\b[^>]*>)', lambda match: match[0] + nav + hero, page, count=1, flags=re.I)
                    page = page.replace("<script>", '<script src="../assets/customer_ui.js"></script><script>', 1)
                    page = page.replace("echarts.init(", "initCustomerLegacyChart(")
                    workbook = folder / chapters[key]["workbook"]
                    shutil.copy2(stem.with_suffix(".xlsx"), workbook)
                    if key == "inventory":
                        add_hardware_sheets(workbook, inventory_models[name]["rows"])
                (folder / (key + ".html")).write_text(page, encoding="utf-8")
        for site in entries:
            if "performance" not in site["chapters"]:
                continue
            name, folder = site["site"], site["folder"]
            audit = review / folder
            audit.mkdir()
            print(f"Generating PA Excel: {name}", flush=True)
            workbook = site["chapters"]["performance"]["workbook"]
            site["pa_cells_checked"] = pa_excel(pa_models[name], output / folder / workbook,
                                                audit, project, get_path("node") if config.get("node") else None,
                                                get_path("artifact_runtime") if config.get("artifact_runtime") else None)
        (output / "index.html").write_text(customer_index(entries, css, as_of), encoding="utf-8")
        archive = output.parent / (output.name + ".zip")
        delivery = delivery_archive(output, archive)
        manifest = {"status": "generated", "as_of": as_of.isoformat(), "sites": entries, "delivery": delivery,
                    "pa_prepare": prepared, "pa_comparison": compared,
                    "outputs": {str(f.relative_to(output)).replace("\\", "/"): sha256(f.read_bytes())
                                for f in sorted(output.rglob("*")) if f.is_file()}}
        if knowledge:
            manifest["hardware_eos_reference"] = {"file": knowledge.name, "sha256": sha256(knowledge.read_bytes())}
        save_json(review / "run.json", manifest)
        return {"index": str(output / "index.html"), "archive": str(archive), "sites": len(entries)}
    except Exception as error:
        (output / "index.html").unlink(missing_ok=True)
        save_json(review / "failure.json", {"error": str(error)})
        raise
