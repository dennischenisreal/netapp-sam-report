---
name: netapp-pa-report-portable
description: 从离线 NetApp ONTAP Performance Archive（PA）归档生成九页 Excel 性能报告。适用于单站点、单采样批次的性能、热点卷、网络和 FabricPool 分析，可用同期 ASUP 补充端口角色。
---

# NetApp PA Report

从本 Skill 的实际安装目录定位 `runtime/run_pa_report.py` 和 [指标口径](runtime/skills/netapp-pa-report/references/report-contract.md)。使用该目录内的脚本，避免调用系统中同名的生产 Skill。

1. 确认一个站点、一个采样批次、唯一运行标签，以及可选的同站同期 ASUP 目录。不同采样窗口分别运行。
2. 首次准备时运行 `python "<skill-dir>/prepare.py"`，在包内建立隔离 Python 环境、连接已有的 Artifact Tool 并执行依赖检查。用它输出的 Python 路径运行后续命令。已有自备运行环境时也可直接用对应 Python 执行 `runtime/run_pa_report.py --doctor`。依赖缺失时给出具体缺项。
3. 执行 `python "<skill-dir>/runtime/run_pa_report.py" --source "<PA目录>" --site "<站点>" --label "<唯一标签>"`。有同期 ASUP 时加 `--asup "<目录>"`，目录直接包含 .7z。可用 `--work-root "<私有运行目录>"` 将运行证据与包分开。
4. 交付脚本返回的已校验 Excel 路径，说明实际采样窗口和数据缺口。需要归档时先配置 `runtime/config/project.local.json` 中的 `reports_root`，然后用 `--publish`。正式文件日期取本批最晚请求采样结束日（UTC+08:00），同日默认拒绝覆盖。工作簿与运行证据留在用户本机。

缺少 ASUP 时端口角色保持未知。跨期比较使用 Trend Skill，保留来源工作簿和真实采样窗口。
