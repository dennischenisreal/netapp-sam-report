import html
import json


def complete_sum(values):
    values = list(values)
    return sum(values) if values and all(value is not None for value in values) else None


def usage(used, total):
    return used / total if used is not None and total else None


def capacity_model(controllers, volumes, months):
    from generate_capacity_report import controller_series
    from trend_model import dataset_fingerprint, index_rows, number, text

    latest = months[-1]
    prior = months[-2] if len(months) > 1 else None
    node_series = controller_series(controllers, months)
    node_index = {
        month: {(text(row["Cluster Name"]), text(row["Node"])): row
                for row in controllers[month].to_dict("records")}
        for month in months
    }
    vol_index = {month: index_rows(volumes[month].to_dict("records")) for month in months}

    def aggregate(rows, used_key, total_key):
        used = complete_sum(number(row.get(used_key)) for row in rows)
        total = complete_sum(number(row.get(total_key)) for row in rows)
        return {"used": used, "total": total, "usage": usage(used, total), "count": len(rows)}

    groups = {}
    series = []
    for cluster in sorted({key[0] for index in node_index.values() for key in index}):
        keys = {month: {key for key in node_index[month] if key[0] == cluster} for month in months}
        by_month = [aggregate([node_index[month][key] for key in sorted(keys[month])],
                              "Used (TB)", "Total (TB)") for month in months]
        current = by_month[-1].copy()
        current.update(name=cluster, delta=None)
        if prior and keys[latest] and keys[latest] == keys[prior]:
            old, new = by_month[-2]["used"], current["used"]
            if old is not None and new is not None:
                current["delta"] = new - old
        if current["count"]:
            groups[cluster] = current
        series.append({"name": cluster,
                       "used": [sample["used"] for sample in by_month],
                       "total": [sample["total"] for sample in by_month],
                       "nodes": [{"name": row["node"], "data": row["values"]}
                                 for row in node_series if row["cluster"] == cluster]})

    periods = []
    for month in months:
        year, number_month, day = controllers[month].attrs["period"]
        periods.append((f"{year:04d}-{number_month:02d}" + (f"-{day:02d}" if day else "")) if year
                       else (month + (f"{day}日" if day else "")))
    volume_growth_available = bool(prior and (
        all(volumes[month].attrs["period"][2] for month in (prior, latest))
        or dataset_fingerprint(vol_index[prior]) != dataset_fingerprint(vol_index[latest])
    ))
    objects = []
    for identity, row in sorted(vol_index[latest].items()):
        by_month = [vol_index[month].get(identity, {}) for month in months]
        values = [number(sample.get("Used (TB)")) for sample in by_month]
        inode = [number(sample.get("Files Used (亿)")) for sample in by_month]
        old = values[-2] if volume_growth_available else None
        new = values[-1]
        total = number(row.get("Volume Size (TB)"))
        delta = None if old is None or new is None else new - old
        objects.append({"cluster": identity[0], "svm": identity[1], "name": identity[2],
                        "used": new, "total": total, "usage": usage(new, total), "delta": delta,
                        "percent": delta / old if delta is not None and old else None,
                        "values": values, "inode": inode})
    observed = [obj for obj in objects if obj["total"] is not None and obj["used"] is not None]
    volume = {"used": complete_sum(obj["used"] for obj in observed),
              "total": complete_sum(obj["total"] for obj in observed),
              "count": len(objects), "observed": len(observed)}
    volume["usage"] = usage(volume["used"], volume["total"])
    return {"periods": periods, "controller": aggregate(list(node_index[latest].values()), "Used (TB)", "Total (TB)"),
            "volume": volume,
            "clusters": list(groups.values()), "clusterSeries": series, "objects": objects,
            "duplicateNotes": [f"{periods[i]} 与 {frame.attrs['duplicate_dataset_of']} 的卷清单相同，仅有月精度。"
                               for i, frame in enumerate(volumes[month] for month in months)
                               if frame.attrs.get("duplicate_dataset_of")]}


def capacity_sheets(excel_path, model):
    from generate_capacity_report import style_sheet
    from openpyxl import load_workbook

    workbook = load_workbook(excel_path)
    summary = workbook.create_sheet("站点容量概览", 0)
    summary.append(["范围", "采样期", "对象数", "总量 (TB)", "已用 (TB)", "使用率", "统计范围"])
    for label, row in (("控制器容量", model["controller"]), ("报告卷容量", model["volume"])):
        coverage = f'{row["observed"]} / {row["count"]} 个卷有完整读数' if "observed" in row else "控制器容量"
        summary.append([label, model["periods"][-1], row["count"], row["total"], row["used"], row["usage"], coverage])
    summary.append(["口径", "控制器和卷为不同层级，各自汇总。卷使用率以有分配量和已用量的卷为范围。"])
    summary.merge_cells("B4:G4")
    summary.append(["增长对比", " → ".join(model["periods"][-2:]) + "。按两期均有有效观测的已用容量计算。"])
    summary.merge_cells("B5:G5")
    style_sheet(summary)
    summary.auto_filter.ref = "A1:G3"
    summary.column_dimensions["G"].width = 26
    for cell in summary["F"][1:3]:
        cell.number_format = "0.0%"
    for title, records, headers, fields in (
        ("集群容量清单", model["clusters"], ["集群", "控制器数", "总量 (TB)", "已用 (TB)", "使用率", "较上期已用变化 (TB)"],
         ["name", "count", "total", "used", "usage", "delta"]),
        ("卷容量清单", model["objects"], ["集群", "SVM", "卷", "分配 (TB)", "已用 (TB)", "使用率", "较上期已用变化 (TB)", "较上期增长率"],
         ["cluster", "svm", "name", "total", "used", "usage", "delta", "percent"]),
    ):
        sheet = workbook.create_sheet(title, 1 if title == "集群容量清单" else 2)
        sheet.append(headers)
        for row in sorted(records, key=lambda row: (row["delta"] is None, -(row["delta"] or 0), row["name"])):
            sheet.append([row[key] for key in fields])
        style_sheet(sheet)
        for key in ("usage", "percent"):
            if key in fields:
                for (cell,) in sheet.iter_rows(min_row=2, min_col=fields.index(key)+1, max_col=fields.index(key)+1):
                    cell.number_format = "0.0%"
    workbook.save(excel_path)


def capacity_body(model):
    esc = html.escape

    def measure(value, unit="", signed=False):
        if value is None:
            return "—"
        return format(value, "+,.2f" if signed else ",.2f") + unit

    def pct(value):
        return format(value, ".1%") if value is not None else "—"

    def table(headers, rows):
        return '<div class="customer-scroll"><table><thead><tr>' + "".join(
            f"<th scope='col'>{esc(header)}</th>" for header in headers
        ) + "</tr></thead><tbody>" + "".join(
            ('<tr class="capacity-high-row">' if high else "<tr>") + "".join(
                ('<td class="capacity-usage"><span>' + esc(str(cell)) + '</span><span>' +
                 ('<b class="capacity-high-label">偏高</b>' if high else '') + '</span></td>'
                 if header == "使用率" else f"<td>{esc(str(cell))}</td>")
                for header, cell in zip(headers, row, strict=True)
            ) + "</tr>" for row, high in rows
        ) + "</tbody></table></div>"

    def top(records):
        return sorted((row for row in records if row["delta"] is not None and row["delta"] > 0),
                      key=lambda row: (-row["delta"], row["name"]))

    def growth_panel(title, rows, volume=False):
        items = "".join(f'<li><span>{esc(row["name"])}' +
                        (f'<small>{esc(row["cluster"])} / {esc(row["svm"])}</small>' if volume else "") +
                        f'</span><strong>{measure(row["delta"], " TB", signed=True)}</strong></li>'
                        for row in rows[:5])
        return f'<article class="customer-panel"><h3>{title}</h3>' + (
            f'<ol class="growth-list">{items}</ol>' if items else '<p>这两期暂无可确认的正增长。</p>'
        ) + "</article>"

    period = model["periods"][-1]
    windows = esc(" → ".join(model["periods"][-2:]))
    cluster_top, volume_top = top(model["clusters"]), top(model["objects"])
    volume = model["volume"]
    metrics = "".join(
        f'<article class="customer-panel capacity-kpi"><h3>{label}</h3><strong>{value}</strong><p>{hint}</p></article>'
        for label, value, hint in (
            ("站点总容量", measure(model["controller"]["total"], " TB"), f'{len(model["clusters"])} 个集群 · {model["controller"]["count"]} 台控制器'),
            ("站点已用容量", measure(model["controller"]["used"], " TB"), "控制器已用汇总"),
            ("站点容量使用率", pct(model["controller"]["usage"]), "控制器已用总和 ÷ 总容量"),
            ("有完整读数的卷 · 已用量", measure(volume["used"], " TB"),
             f'{volume["observed"]:,} / {volume["count"]:,} 个卷 · 分配 {measure(volume["total"], " TB")} · 使用率 {pct(volume["usage"])}'),
        ))
    cluster_table = table(["集群", "控制器", "总容量 (TB)", "已用 (TB)", "使用率", "较上期已用 (TB)"],
                          (([r["name"], r["count"], measure(r["total"]), measure(r["used"]), pct(r["usage"]),
                             measure(r["delta"], signed=True)], r["usage"] is not None and r["usage"] > 0.8)
                           for r in model["clusters"]))
    charts = "".join(
        f'<article class="customer-panel"><h3>{esc(item["name"])}</h3><div class="customer-chart" data-cluster="{i}" '
        f'role="img" aria-label="{esc(item["name"])}集群容量趋势"></div>'
        f'<details><summary>查看节点已用量</summary><div class="customer-chart" data-nodes="{i}" role="img" aria-label="节点已用量趋势"></div></details></article>'
        for i, item in enumerate(model["clusterSeries"]))
    options = "".join(f'<option value="{esc(item["name"])}">{esc(item["name"])}</option>' for item in model["clusterSeries"])
    notices = "".join(f"<li>{esc(note)}</li>" for note in model["duplicateNotes"])
    payload = json.dumps(model, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    return f'''
<main class="customer-main capacity-main">
  <nav class="capacity-sections" aria-label="容量专题">
    <a href="#summary">容量概览</a><a href="#clusters">集群趋势</a><a href="#volumes">卷趋势</a>
  </nav>
  <section id="summary"><h2>站点容量概览</h2><p class="capacity-note">最近 SAM 采样 {esc(period)}。控制器容量和卷容量分别汇总。</p>
    <div class="capacity-kpis">{metrics}</div>
    <h3 class="capacity-growth-title">已用容量增长最快 · {windows}</h3>
    <p class="capacity-note">按最近两期已用量增加的 TB 排名。集群需控制器范围一致，卷需集群、SVM 和卷名一致。缺少可比数据以「—」显示。</p>
    <div class="customer-chart-grid">{growth_panel("集群 TOP 5", cluster_top)}{growth_panel("卷 TOP 5", volume_top, True)}</div>
    <div class="customer-panel capacity-cluster-list"><h3>集群容量清单</h3>
      <p class="capacity-note">使用率超过 80% 标为偏高。</p>{cluster_table}</div>
  </section>
  <section id="clusters"><h2>集群容量趋势</h2><p class="capacity-note">按集群查看控制器总容量与已用量，可展开节点明细。</p>
    <div class="customer-chart-grid">{charts}</div>
  </section>
  <section id="volumes"><h2>卷容量与 Inode 趋势</h2>
    <div class="customer-panel"><div class="capacity-filters">
      <label>集群<select id="capacity-cluster"><option value="">全部集群</option>{options}</select></label>
      <label>排序与指标<select id="capacity-metric"><option value="used">按本期已用容量</option><option value="delta">按较上期已用增长</option><option value="inode">按本期 Inode 用量</option></select></label>
      <label>图表对象数<select id="capacity-limit"><option>5</option><option selected>10</option><option>20</option></select></label>
    </div><div class="customer-chart" id="capacity-volume" role="img" aria-label="卷趋势"></div>
    <p class="capacity-note" id="capacity-volume-empty" hidden>暂无符合条件的卷。</p>
    <div class="customer-scroll"><table id="capacity-volume-table"><thead><tr>
      <th scope="col">卷 / SVM / 集群</th><th scope="col">分配 (TB)</th><th scope="col">已用 (TB)</th><th scope="col">使用率</th><th scope="col">较上期已用 (TB)</th><th scope="col">本期 Inode (亿)</th>
    </tr></thead><tbody></tbody></table></div></div>
  </section>
  <details class="customer-panel"><summary>采样与口径</summary><p>控制器与报告卷的单位沿用 SAM。卷范围沿用 SAM 趋势筛选。原始缺测保留为空，历史图表保留断点。卷列表和历史数值可查阅 Excel。已用量增长与容量扩容分别解读。</p>
  {"<ul>" + notices + "</ul>" if notices else ""}</details>
</main><script id="capacity-data" type="application/json">{payload}</script>'''
