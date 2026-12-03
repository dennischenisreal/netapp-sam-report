from collections import Counter
import json

from .catalog import sha256
from .comparison import command, sample_key
from .metrics import REGISTRY


SECTIONS = {
    "nodes": ("节点", "CPU、IOPS、吞吐与采样区间延迟。CPU P95不是单次IO延迟P95。"),
    "volumes": ("卷与热点", "业务TOP不含节点根卷；全量明细保留根卷。延迟榜不等于繁忙且高延迟，正式负载门槛未启用。"),
    "network_ports": ("网络端口", "RX、TX分别展示。合计带宽比不是单向利用率；错误分类可能重叠，不相加。用途来自非PA同窗ASUP。"),
    "fg_groups": ("FG大卷分布", "按源大卷ID连接成员与承载节点。保留低负载不判偏斜及覆盖限制；实收成员不是配置全集。"),
    "fg_members": ("FG成员", "相对热点仅代表共同有效窗；不与逻辑大卷重复累计。"),
    "fg_nodes": ("FG节点分布", "同时查看本节点成员数、负载占比和每成员归一化倍数，避免仅以总量判断均衡。"),
    "fabricpool": ("FabricPool云端IO", "PUT为下沉相关云端写入，归属未确认；GET与GET_MULTIRANGE分开。延迟待同窗校准，不换算整月流量、冷数据下沉或净释放容量。"),
}

CHARTS = {
    "nodes": ["cpu_mean", "cpu_interval_p95", "cpu_high_minutes", "iops_mean", "throughput_mean", "latency_mean"],
    "volumes": ["iops_mean", "throughput_mean", "latency_mean", "read_iops", "write_iops", "other_iops", "read_io_size", "write_io_size"],
    "network_ports": ["rx_utilization_peak", "tx_utilization_peak", "rx_throughput_mean", "tx_throughput_mean",
                      "combined_utilization_mean", "rx_errors_increment", "tx_errors_increment",
                      "rx_discards_increment", "rx_no_buffers_increment", "rx_total_discards_increment"],
    "fg_groups": ["iops_cv", "throughput_cv", "hottest_iops_share", "hottest_throughput_share", "skew_minutes", "iops_mean"],
    "fg_members": ["iops_mean", "throughput_mean", "latency_mean", "iops_peer_ratio", "hotspot_minutes"],
    "fg_nodes": ["iops_normalized", "throughput_normalized", "iops_share", "throughput_share", "member_count"],
    "fabricpool": ["throughput_mean", "iops_mean", "latency_mean"],
}

LIMITATIONS = [
    "首月基线预览。短窗口采样不是整月均值；没有环比、增长、预测或持续热点结论。",
    "各site范围可能重叠，不汇总成互斥跨site总量。节点、逻辑卷与FG成员是不同层级，不重复相加。",
    "真实0与缺测分开。未知指标专属分钟/边界保持未知，不从整体覆盖率或最短错误时长反推分母。",
    "源软件与计算版本未知。普通PA指标保留源实验口径；FabricPool延迟待同窗校准。",
    "繁忙且高延迟正式筛选关闭。候选IOPS≥100或吞吐≥1MiB/s、延迟>10ms尚未批准，且需要有效窗对齐。",
]

REASONS = {
    "column_absent": "源表缺列", "source_na": "源N/A", "blank_source": "源空白",
    "no_nonzero_activity_observed": "本窗口未见有效非零活动，配置与实际活动未知",
    "non_numeric_source": "源非数值", "non_finite_source": "源非有限值",
}


def row_key(record):
    return sha256(json.dumps([*sample_key(record), record["object_type"], record["object_id"]],
                             ensure_ascii=False).encode())[:24]


def display_name(record):
    source = record["source_values"]
    table = record["object_type"]
    if table == "network_ports":
        return f"{source.get('节点', '')} / {source.get('端口', '')}"
    if table == "fabricpool":
        direction = "活动未知" if record["observation_state"] == "no_nonzero_activity_observed" else command(record)
        return f"{source.get('节点', '')} / {direction or '活动未知'} / {source.get('PA存储句柄', 'N/A')}"
    if table == "fg_nodes":
        return f"{source.get('卷', '')} / {source.get('承载节点', '')}"
    return str(next((source.get(header) for header in ("成员卷", "逻辑卷", "卷", "节点")
                     if source.get(header)), record["object_id"]))


def build_model(records, comparison, rankings):
    selected = [record for record in records if record["object_type"] in SECTIONS]
    if len({record["period"] for record in selected}) != 1:
        raise ValueError("Step 3 preview accepts one real baseline period only")
    if comparison["mode"] != "baseline_only":
        raise ValueError("Step 3 preview requires baseline-only comparison")
    lookup = {(*sample_key(record), record["object_type"], record["object_id"]): record for record in selected}
    observations = comparison["observations"]
    if len(lookup) != len(selected) or len(observations) != len(lookup):
        raise ValueError("Comparison/preparation object coverage mismatch")
    statuses = {}
    for item in observations:
        key = (*item["sample"], item["object_type"], item["object_id"])
        if key not in lookup or key in statuses:
            raise ValueError("Comparison identity mismatch or duplicate")
        source_record = lookup[key]
        if item["current_source"]["source"] != source_record["source"]:
            raise ValueError("Comparison source differs from preparation")
        for name, metric in source_record["metrics"].items():
            compared = item["metrics"][name]
            if compared["current"] != metric["value"] or compared["unit"] != metric["unit"]:
                raise ValueError("Comparison metric differs from preparation")
            if compared["status"] not in {"baseline_only", "not_comparable"}:
                raise ValueError("Baseline preview cannot include comparison values")
            if any(compared.get(field) is not None for field in (
                "absolute_change", "relative_change", "percentage_point_change"
            )):
                raise ValueError("Baseline preview cannot include growth")
        statuses[key] = {name: metric["status"] for name, metric in item["metrics"].items()}
    sites = []
    for site in sorted({record["site"] for record in selected}):
        site_records = [record for record in selected if record["site"] == site]
        rows = []
        for record in site_records:
            key = (*sample_key(record), record["object_type"], record["object_id"])
            rows.append({**{field: value for field, value in record.items() if not field.startswith("_")},
                         "key": row_key(record), "name": display_name(record),
                         "cluster": str(record["source_values"].get("集群", "")),
                         "command": command(record) if record["object_type"] == "fabricpool" and
                         record["observation_state"] != "no_nonzero_activity_observed" else None,
                         "metric_status": statuses[key]})
        counts = Counter(record["object_type"] for record in rows)
        states = Counter(record["command"] or "unknown" for record in rows if record["object_type"] == "fabricpool")
        sites.append({
            "site": site, "slug": "site-" + sha256(site.encode())[:10],
            "clusters": sorted({record["cluster"] for record in rows}),
            "counts": dict(counts),
            "business_volumes": sum(record["object_type"] == "volumes" and record["business_hotspot_eligible"] for record in rows),
            "cloud_states": dict(states), "records": rows,
        })
    return {
        "report_version": "1.0.0", "mode": "baseline_only", "period": selected[0]["period"],
        "sections": {table: {"title": title, "note": note, "charts": CHARTS[table],
                            "metrics": [spec.to_dict() for spec in REGISTRY[table]]}
                     for table, (title, note) in SECTIONS.items()},
        "limitations": LIMITATIONS, "missing_reasons": REASONS, "sites": sites,
        "activity_policy": rankings["activity_policy"],
        "source_versions": "unknown",
    }


def excel_tables(model, site):
    tables = []
    overview = [
        ["范围", "首月基线登记值"],
        ["site", site["site"]], ["期间", model["period"]], ["比较状态", "仅基线，无增长"],
        ["集群数", len(site["clusters"])], ["节点数", site["counts"].get("nodes", 0)],
        ["非根逻辑卷数", site["business_volumes"]], ["全量逻辑卷数", site["counts"].get("volumes", 0)],
        ["网络端口数", site["counts"].get("network_ports", 0)],
        ["FG大卷数", site["counts"].get("fg_groups", 0)], ["实收FG成员数", site["counts"].get("fg_members", 0)],
        ["FG节点分布行数", site["counts"].get("fg_nodes", 0)],
        ["PUT命令记录", site["cloud_states"].get("PUT", 0)],
        ["GET命令记录", site["cloud_states"].get("GET", 0)],
        ["GET_MULTIRANGE命令记录", site["cloud_states"].get("GET_MULTIRANGE", 0)],
        ["云端未知占位", site["cloud_states"].get("unknown", 0)],
    ]
    tables.append({"name": "性能总览", "note": "对象数不是性能总量。各site可能重叠；云端命令行数不是后端数量。",
                   "headers": overview[0], "rows": overview[1:], "units": {}})
    for table, section in model["sections"].items():
        rows = [record for record in site["records"] if record["object_type"] == table]
        metric_order = list(dict.fromkeys([*section["charts"], *[spec["name"] for spec in section["metrics"]]]))
        specs = sorted(section["metrics"], key=lambda spec: metric_order.index(spec["name"]))
        attributes = list(dict.fromkeys(header for record in rows for header in record["source_values"]
                                        if header not in {spec["header"] for spec in specs}
                                        and header != "资源 ID"))
        throughput_specs = [spec for spec in specs if spec["unit"] == "MiB/s"]
        headers = ["集群", "对象", "业务热点资格" if table == "volumes" else "源观察/类型", "命令",
                   *[spec["header"].replace("MiB/s", "（自动单位）") if spec["unit"] == "MiB/s" else spec["header"] for spec in specs],
                   *["原值MiB/s：" + spec["header"] for spec in throughput_specs],
                   *["源字段：" + header for header in attributes if header != "集群"],
                   "期间", "批次", "修订", "请求开始(+08:00)", "请求结束(+08:00)",
                   "对象ID", "父大卷ID", "承载节点ID", "身份状态", "来源SHA256", "来源Sheet", "来源行",
                   "缺测原因", "逐指标口径JSON（编辑栏查看）", "展示键"]
        values = []
        for record in rows:
            source = record["source_values"]
            missing = "; ".join(
                metric["source_header"] + ": " + model["missing_reasons"].get(metric["missing_reason"], str(metric["missing_reason"]))
                for metric in record["metrics"].values() if metric["value"] is None)
            contract = record["metrics"]
            values.append([
                record["cluster"], record["name"],
                ("是" if record["business_hotspot_eligible"] else "否") if table == "volumes" else
                source.get("观察结论", source.get("相对热点标记", "采样观察")),
                record["command"] or ("活动未知" if table == "fabricpool" else "不适用"),
                *[display_value(record["metrics"][spec["name"]]) for spec in specs],
                *[record["metrics"][spec["name"]]["value"] if record["metrics"][spec["name"]]["value"] is not None
                  else "n.a." for spec in throughput_specs],
                *[source.get(header) for header in attributes if header != "集群"],
                record["period"], record["batch_id"], record["revision"], record["window"]["start"], record["window"]["end"],
                record["object_id"], record["parent_id"], record["hosting_node_id"], record["identity_status"],
                record["source"]["sha256"], record["source"]["sheet"], record["source"]["row"], missing or "无",
                json.dumps(contract, ensure_ascii=False, separators=(",", ":")), record["key"],
            ])
        units = {str(index + 4): spec["unit"] for index, spec in enumerate(specs)}
        units.update({str(len(specs) + index + 4): "raw_MiB/s" for index, spec in enumerate(throughput_specs)})
        throughput_units = {
            str(index + 4): ["GiB/s" if record["metrics"][spec["name"]]["value"] is not None and
                            record["metrics"][spec["name"]]["value"] > 1000 else "MiB/s" for record in rows]
            for index, spec in enumerate(specs) if spec["unit"] == "MiB/s"}
        tables.append({"name": section["title"], "note": section["note"], "headers": headers, "rows": values,
                       "units": units, "throughput_units": throughput_units})
    notes = [["限制", str(index + 1), text] for index, text in enumerate(model["limitations"])]
    notes.extend([["缺测码", code, meaning] for code, meaning in model["missing_reasons"].items()])
    notes.extend([["解释", "逐指标口径JSON", "每行保留原值、单位、有效分钟/边界、校准及缺测原因。长文本请在Excel编辑栏查看；不以行级有效窗冒充指标有效窗。"],
                  ["解释", "源字段", "原始补充字段保留，含后续专题字段；保留不代表本期已分析。"],
                  ["解释", "数值显示", "IOPS显示整数；延迟固定两位小数。吞吐原值>1000MiB/s时除以1024显示GiB/s，否则显示MiB/s，均两位小数。自动单位列混合单位，仅供阅读；Excel吞吐排序、计算请使用原值MiB/s数值列，逐指标JSON也保留原值。极小延迟可能显示0.00但非缺测。"],
                  ["解释", "交互与更新", "Excel为本次基线静态明细，可筛选；HTML提供TOP和对象下钻。后续数据需重新生成，不宣称工作簿自动吸收新文件。"]])
    for record in site["records"]:
        if record["object_type"] == "nodes":
            notes.append(["节点采样窗", record["name"], record["window"]["start"] + " 至 " + record["window"]["end"]])
    for digest in sorted({record["source"]["sha256"] for record in site["records"]}):
        notes.append(["来源SHA256", site["site"], digest])
    for table, section in model["sections"].items():
        for spec in section["metrics"]:
            notes.append(["指标字典：" + section["title"], spec["header"],
                          f"{spec['name']}；单位={spec['unit']}；有效分钟依据={spec['basis']}；校准={spec['calibration']}"])
    tables.append({"name": "采样与口径", "note": "各节点请求窗分别列出。逐指标专属分钟与缺测原因保存在各对象行，未知不补零。",
                   "headers": ["类别", "项目", "内容"], "rows": notes, "units": {}})
    return tables


def display_value(metric):
    value = metric["value"]
    if value is None:
        return "n.a."
    return value / 1024 if metric["unit"] == "MiB/s" and value > 1000 else value
