"""Exercise the customer CLI against SAM and PA workbooks created in-place."""
import argparse
from base64 import b64decode
from datetime import date, timedelta
from gzip import decompress
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.netapp_trend.catalog import sha256
from src.netapp_trend.customer_delivery import stage_sam_years
from src.netapp_trend.customer_report import sam_reports
from src.netapp_trend.pa_adapter import TABLES, parse_grids


def verify_empty_flexgroup():
    sheet = "FlexGroup"
    headers = ["集群", "成员卷", "FlexGroup 大卷"]
    for rows, expected_errors in (
        ([headers], set()),
        ([headers, ["example-cluster", "example-member", "example-parent"]], {"fg_groups", "fg_nodes"}),
        ([], {"fg_members", "fg_groups", "fg_nodes"}),
    ):
        result = parse_grids({sheet: rows})
        assert {issue["table"] for issue in result["issues"] if issue["table"].startswith("fg_")} == expected_errors


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sheet(workbook, name, headers, rows=()):
    page = workbook.create_sheet(name)
    page.append(headers)
    for row in rows:
        page.append(row)


def fixtures(root):
    site = "EXAMPLE-SITE"
    as_of = date(2025, 2, 1)
    (root / "sam" / site).mkdir(parents=True)
    entries = []
    for month in (1, 2):
        day = date(2025, month, 1)
        label = day.isoformat()
        sam = Workbook()
        sam.remove(sam.active)
        controllers = [
            ["example-cluster", f"example-{i}", f"EXAMPLE00{i}", model, "9.16.1",
             "2028-02-01", eos, "2028-02-01", "Example"]
            for i, (model, eos) in enumerate([
                ("FAS8200", as_of - timedelta(days=1)), ("AFF-A700", None),
                ("FAS70", as_of + timedelta(days=365)), ("FAS50", None)], 1)
        ]
        sheet(sam, "Controller Report", ["Cluster Name", "System Name", "Serial Number", "Model", "OS Version",
              "OS EoLS日期", "硬件EOS日期", "维保到期时间", "服务级别"], controllers)
        sheet(sam, "Controller Capacity", ["Cluster Name", "Node", "Total (TB)", "Used (TB)"],
              [[row[0], row[1], 10, 7 + month] for row in controllers])
        sheet(sam, "Volume List", ["Cluster Name", "Volume Name", "SVM名字", "Volume Size (TB)",
              "Used Size (TB)", "Files Used (亿)"], [["example-cluster", "example-volume", "example-svm", 10, month, .1]])
        case_headers = ["Case ID", "Case创建时间", "集群名", "故障部件", "设备型号"]
        sheet(sam, "硬件case", case_headers, [["EXAMPLE01", day, "example-cluster", "Disk", "FAS8200"]])
        sheet(sam, "软件case", case_headers, [["EXAMPLE02", day, "example-cluster", "Protocol", "FAS8200"]])
        sam.save(root / "sam" / site / f"SAM_{day:%Y%m%d}.xlsx")

        pa = Workbook()
        pa.remove(pa.active)
        window = ["窗口开始 UTC+08:00", "窗口结束 UTC+08:00"]
        for table, (name, signature) in TABLES.items():
            page = pa[name] if name in pa.sheetnames else pa.create_sheet(name)
            extra = {
                "nodes": ["资源 ID", *window, "平均 CPU 使用率"],
                "volumes": ["资源 ID", "卷类型", *window, "平均 IOPS"],
                "network_ports": ["资源 ID", *window],
                "fg_members": ["资源 ID", "大卷资源 ID", "SVM"],
                "fabricpool": ["PA存储句柄", "PA实例", "平均 IOPS", "平均 IO MiB/s", "云端平均延迟 ms"],
            }.get(table, [])
            keys = [*sorted(signature), *extra]
            page.append(keys)
            if table == "nodes":
                values = {"集群": "example-cluster", "节点": "example-1", "采样日期": label,
                          "资源 ID": "example-node", window[0]: f"{label} 10:00:00",
                          window[1]: f"{label} 11:00:00", "平均 CPU 使用率": month * .2}
                page.append([values[key] for key in keys])
        path = root / f"example-pa-{month}.xlsx"
        pa.save(path)
        sample_id = f"example-{month}"
        entries.append({"entry_id": sample_id, "site": site, "period": day.strftime("%Y%m"), "batch_id": sample_id,
                        "revision": 1, "path": str(path), "expected_sha256": sha256(path.read_bytes())})
    reference = Workbook()
    reference.active.append(["设备型号", "硬件EOS日期"])
    reference.active.append(["A700", as_of])
    reference.active.append(["FAS8200", as_of + timedelta(days=366)])
    reference.save(root / "hardware.xlsx")
    write_json(root / "inputs.json", {"catalog_version": "1.0", "entries": entries,
                                     "selected_entries": [entry["entry_id"] for entry in entries]})
    write_json(root / "project.json", {"runs_root": str(ROOT / ".local" / "runs"), "timezone": "Asia/Shanghai"})
    return site, as_of


def main():
    verify_empty_flexgroup()
    parser = argparse.ArgumentParser()
    parser.add_argument("--sam-code", type=Path, required=True)
    parser.add_argument("--echarts-package", type=Path, required=True)
    parser.add_argument("--run-id", default="customer-synthetic")
    args = parser.parse_args()
    root = ROOT / ".local" / "synthetic" / args.run_id
    site, as_of = fixtures(root)
    settings = {"sam_root": str(root / "sam"), "sam_code": str(args.sam_code.resolve()),
                "pa_project_config": str(root / "project.json"), "pa_catalog": str(root / "inputs.json"),
                "hardware_eos_reference": str(root / "hardware.xlsx"), "echarts_package": str(args.echarts_package.resolve()),
                "sites": [{"site": site, "sam": site, "pa": site}]}
    write_json(root / "settings.json", settings)
    command = [sys.executable, str(ROOT / "trend.py"), "customer", "--settings", str(root / "settings.json"),
               "--run-id", args.run_id, "--as-of", as_of.isoformat()]
    subprocess.run(command, check=True)
    output = ROOT / "outputs" / args.run_id
    with ZipFile(output.with_suffix(".zip")) as archive:
        assert archive.testzip() is None and "index.html" in archive.namelist()
        assert len([name for name in archive.namelist() if name.endswith(".xlsx")]) == 4
        assert len([name for name in archive.namelist() if name.endswith(".html")]) == 5
    performance = next(output.rglob("performance.html")).read_text(encoding="utf-8")
    compressed = re.search(r'<script id="report-data" type="application/octet-stream">([^<]+)</script>', performance)
    assert compressed and len(json.loads(decompress(b64decode(compressed[1])))["batches"]) == 2
    assert 'id="pa-loading"' in performance
    sys.path.insert(0, str(args.sam_code.resolve()))
    from report_dates import parse_report_period, select_report_files

    rollover = root / "rollover"
    (rollover / site).mkdir(parents=True)
    examples = ["SAM_11月.xlsx", "SAM_12月_20260102_150000.xlsx", "SAM_1月3日_20260104_150000.xlsx"]
    evidence = []
    for name in examples:
        path = rollover / site / name
        path.write_bytes(name.encode("utf-8"))
        evidence.append({"file": name, "sha256": sha256(path.read_bytes())})
    stage_sam_years(rollover, {site: evidence}, {evidence[0]["sha256"]: 2025}, parse_report_period)
    assert list(select_report_files(rollover / site)) == ["2025年11月", "2025年12月", "2026年1月"]
    assert parse_report_period(rollover / site / examples[1]) == (2025, 12, 0)
    assert parse_report_period(rollover / site / examples[2]) == (2026, 1, 3)
    inventory = next(output.rglob("*设备盘点*.xlsx"))
    book = load_workbook(inventory, read_only=True)
    rows = list(book["硬件EOS逐台核对"].values)[1:]
    assert [row[7] for row in rows] == [-1, 0, 365, None]
    assert "日期冲突" in rows[0][-1] and "本地知识库补齐" in rows[1][-1]
    assert book["硬件EOS提醒"].max_row == 4
    assert tuple(next(book["EOS状态统计"].iter_rows(min_row=3,max_row=3,values_only=True))[1:]) == (1,0,1,1,1)
    book.close()
    (root / "sam" / site / "SAM_20250301.xlsx").write_bytes(b"broken synthetic workbook")
    try:
        sam_reports(args.sam_code.resolve(), root / "sam", root / "must-fail", as_of, [site], ROOT)
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError("SAM unexpectedly fell back to an earlier input")
    print("Customer workflow passed: four HTML/Excel chapters, archive, EOS boundaries and invalid-newest SAM")


if __name__ == "__main__":
    main()
