---
name: netapp-trend-report-portable
description: 从多期 NetApp SAM 与 PA Excel 报告生成跨站点 Trend Report，覆盖容量、性能、设备盘点和 Case，输出离线 HTML、分章 Excel 和分享 ZIP。
---

# NetApp Trend Report

从本 Skill 的实际安装目录定位 `runtime/trend.py`。使用 [联合报告口径](runtime/skills/trend-report/references/customer-report.md) 核对章节、身份、采样窗口及缺测规则。

1. 确认 SAM 历史目录、PA 工作簿、站点映射、报告截止日期和唯一运行 ID。沿用已认可批次；登记新增批次或修订时保留实际采样窗口和 SHA-256。
2. 首次运行 `python "<skill-dir>/prepare.py"` 以建立隔离 Python 环境并下载经校验的 ECharts 5.4.3。后续命令使用它输出的 Python 路径。可通过 `--demo <唯一ID>` 先生成虚构两期报告。正式输入按 `runtime/config/customer.example.json`、`project.example.json` 和 `inputs.example.json` 配置，相对路径以各配置文件所在目录为基准。
3. 可运行 `python "<skill-dir>/runtime/trend.py" discover --root "<PA工作簿目录>"` 获取文件路径和哈希。核对工作簿内的采样窗口与站点后，将要使用的登记项加入 `selected_entries`。
4. 运行 `python "<skill-dir>/runtime/trend.py" customer --settings "<配置文件>" --run-id "<唯一ID>" --as-of YYYY-MM-DD`。在 Skill 的 `runtime/outputs/<唯一ID>/` 检查首页、站点切换与 Excel 下载。交付 `index.html` 和同名 ZIP，证据保留在本机。

保留实际采样日期、缺测标记和兼容性判断。单期数据作为基线。客户文件、配置和报告保留在用户本地。
