from collections import defaultdict
from copy import copy
from datetime import date, datetime
from html import escape
from pathlib import Path
import json
import re

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill


def hardware_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def model_key(value):
    return re.sub(r"[-\s]+", "", str(value).upper())


def inventory_index(path, sheet):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        values = iter(book[sheet].values)
        columns = next(values)
        return [dict(zip(columns, row)) for row in values if any(cell is not None for cell in row)]
    finally:
        book.close()


# These abbreviations describe the same AFF system in the local platform workbook.
AFF_ALIASES = {
    "AFFA1K": "A1K", "AFFA400": "A400", "AFFA70": "A70",
    "AFFA700": "A700", "AFFA900": "A900", "AFFC400": "C400",
}


def hardware_reference(path):
    if path is None:
        return {}
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book.active.title
    finally:
        book.close()
    reference = defaultdict(set)
    for row in inventory_index(path, sheet):
        if row.get("设备型号"):
            reference[model_key(row["设备型号"])].add(hardware_date(row.get("硬件EOS日期")))
    return dict(reference)


def build_inventory(source, reference, as_of):
    clusters = defaultdict(set)
    owners = defaultdict(set)
    incomplete = False
    audit = []
    for row in inventory_index(source, "Controller Report"):
        cluster = str(row.get("Cluster Name") or "").strip()
        serial = str(row.get("Serial Number") or "").strip()
        if cluster and cluster.casefold() not in {"n/a", "na", "none", "nan", "-", "未知", "暂无"}:
            clusters[cluster.casefold()]
            if serial and serial.casefold() not in {"n/a", "na", "none", "nan", "-", "未知", "暂无"}:
                clusters[cluster.casefold()].add(serial.casefold())
                owners[serial.casefold()].add(cluster.casefold())
            else:
                incomplete = True
        else:
            incomplete = True
        model = str(row.get("Model") or "")
        sam = hardware_date(row.get("硬件EOS日期"))
        key = model_key(model)
        match = reference.get(key, reference.get(AFF_ALIASES.get(key), set()))
        ref = next(iter(match)) if len(match) == 1 else None
        effective = sam or ref
        days = (effective - as_of).days if effective else None
        state = ("日期待确认" if days is None else "已过期" if days < 0 else
                 "365 天内到期" if days <= 365 else "超过 365 天")
        note = ("日期冲突，采用 SAM 原值" if sam and ref and sam != ref else
                "知识库存在多条不同记录" if len(match) > 1 else
                "SAM 与本地知识库一致" if sam and sam == ref else
                "SAM 有日期，知识库缺少可核对日期" if sam else
                "本地知识库补齐" if ref else
                "知识库未给出日期" if match else "本地知识库无同型号记录")
        audit.append([model, cluster, row.get("System Name"), serial, sam, ref, effective, days, state, note])
    audit.sort(key=lambda row: (row[7] is None, row[7] or 0, row[0], row[1], row[3]))
    pairs = (None if incomplete or any(len(group) > 1 for group in owners.values())
             else sum(len(members)//2 for members in clusters.values()))
    return {"cluster_count": len(clusters) or None, "pair_count": pairs if clusters else None,
            "unpaired": sum(len(members)%2 for members in clusters.values()), "rows": audit}


HEADERS = ("型号", "集群", "控制器", "序列号", "SAM EOS", "知识库 EOS", "采用的 EOS 日期", "剩余天数", "状态", "核对结果")


def hardware_band(days):
    if days is None:
        return "暂无数据"
    if days < 0:
        return "已过期"
    if days <= 90:
        return "90天内过期"
    if days <= 180:
        return "180天内过期"
    return "正常"


def hardware_bands(rows):
    return {name: sum(hardware_band(row[7]) == name for row in rows)
            for name in ("正常", "180天内过期", "90天内过期", "已过期", "暂无数据")}


def reconcile_inventory_html(page, rows):
    match = re.search(r"\bvar charts = (\{[^\r\n]*\});", page)
    if not match:
        raise ValueError("Cannot locate the inventory chart payload")
    charts = json.loads(match[1])
    bar = charts["eosBar"]
    column = bar["categories"].index("硬件EOS状态")
    for name, count in hardware_bands(rows).items():
        bar[name][column] = count
    page = page[:match.start(1)] + json.dumps(charts, ensure_ascii=False).replace("<", "\\u003c") + page[match.end(1):]
    page = re.sub(r"<tr>(?:(?!</tr>).)*<td>硬件EOS</td>(?:(?!</tr>).)*</tr>", "", page, flags=re.S)
    return page.replace("四、即将到期预警（1年内）", "ONTAP 与维保即将到期预警（1年内）")


def add_hardware_sheets(workbook, rows):
    book = load_workbook(workbook)
    try:
        summary = book["EOS状态统计"]
        for column, count in enumerate(hardware_bands(rows).values(), 2):
            summary.cell(3, column, count)
        detail = book["设备汇总表"]
        checked = {(row[1], row[2], row[3]): row for row in rows}
        for cells in detail.iter_rows(min_row=2):
            cluster, controller, serial = (cells[i].value for i in (0, 1, 2))
            row = checked[(str(cluster or "").strip(), controller, str(serial or "").strip())]
            cells[7].value = row[6].isoformat() if row[6] else "暂无"
            band = hardware_band(row[7])
            cells[8].value = "暂无" if band == "暂无数据" else band
            if row[7] is not None and row[7] <= 365:
                cells[7].fill = PatternFill("solid", fgColor="FCE2D6" if row[7] < 0 else "FFF2CC")
        upcoming = book["即将到期预警"]
        for index in range(upcoming.max_row, 1, -1):
            if upcoming.cell(index, 3).value == "硬件EOS":
                upcoming.delete_rows(index)
        for row in rows:
            if row[7] is not None and 0 <= row[7] <= 365:
                upcoming.append([row[2], row[1], "硬件EOS", row[6].isoformat(), row[7]])
                for cell in upcoming[upcoming.max_row]:
                    cell.font = copy(upcoming.cell(2, cell.column).font)
        for title, entries in (
            ("硬件EOS提醒", [row for row in rows if row[7] is not None and row[7] <= 365]),
            ("硬件EOS逐台核对", rows),
        ):
            sheet = book.create_sheet(title)
            sheet.append(HEADERS)
            for row in entries:
                sheet.append(row)
            for cell in sheet[1]:
                cell.fill = PatternFill("solid", fgColor="EAF2FB")
                cell.font = Font(bold=True, color="19304D")
                sheet.column_dimensions[cell.column_letter].width = 40 if cell.column == 10 else 20
            for row in sheet.iter_rows(min_row=2):
                for cell in row[4:7]:
                    cell.number_format = "yyyy-mm-dd"
                if row[8].value in ("已过期", "365 天内到期"):
                    row[8].fill = PatternFill("solid", fgColor="FCE2D6" if row[8].value == "已过期" else "FFF2CC")
                row[9].alignment = Alignment(wrap_text=True)
            sheet.freeze_panes = "D2"
            sheet.auto_filter.ref = sheet.dimensions
        book.save(workbook)
    finally:
        book.close()


def hardware_panel(rows, source, knowledge, as_of, end):
    counts = {status: sum(row[8] == status for row in rows)
              for status in ("已过期", "365 天内到期", "日期待确认")}
    alerts = []
    for row in rows:
        if row[7] is None or row[7] > 365:
            continue
        cells = [row[0], row[1], row[2], row[6], f"已过 {abs(row[7])} 天" if row[7] < 0 else f"剩余 {row[7]} 天"]
        style = "warning" if row[7] < 0 else "caution"
        alerts.append("<tr>" + "".join(f"<td>{escape(str(value or '—'))}</td>" for value in cells) +
                      f'<td class="{style}">{row[8]}</td></tr>')
    summary = " · ".join(f"{status} {count} 台" for status, count in counts.items())
    table = ('<div class="customer-scroll"><table class="summary-table"><thead><tr>'
             + "".join(f'<th scope="col">{title}</th>' for title in ("型号", "集群", "控制器", "EOS 日期", "天数", "状态"))
             + f'</tr></thead><tbody>{"".join(alerts)}</tbody></table></div>') if alerts else '<p>当前没有已知日期落入提醒范围的控制器。</p>'
    return (f'<section class="customer-panel inventory-eos-rule"><h2>硬件 EOS 提醒</h2><p><strong>{summary}</strong></p>'
            f'<p>报告基准日 {as_of}。已过期指早于基准日。365 天内到期指从基准日到 {end}，含首尾。</p>{table}'
            '<details><summary>核对口径与来源</summary>'
            f'<p>原始日期来自 {escape(source)} 的 Controller Report「硬件EOS日期」。'
            f'用 {escape(knowledge or "本地知识库未配置")} 逐型号复核 SAM 日期并补齐可确认的空值。</p>'
            '<p>提醒、图表和 Excel 汇总使用同一核对结果。原始日期及冲突见 Excel「硬件EOS逐台核对」。</p></details></section>')
