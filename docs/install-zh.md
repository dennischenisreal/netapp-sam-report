# 安装与首次运行

先从 [首页](../README.md) 下载所需的单个 Skill ZIP。以下示例以 Windows PowerShell 为主，替换路径后执行。每个包的顶层都有 `SKILL.md`。PA 和 Trend 的完整可运行源码在 `runtime/`，SAM 的运行载荷在 `assets/runtime.zip`。

## 在 Agent 中发现 Skill

| 客户端 | 操作 |
| --- | --- |
| Codex | 将 ZIP 解压到当前项目的 `.agents/skills/<Skill 名>/`，使 `SKILL.md` 直接位于 Skill 名目录下。从这个项目开启新对话，输入 `$` 查找 Skill。 |
| WorkBuddy | 打开「技能 → 添加技能 → 上传技能」，选择原始 Skill ZIP，启用后打开技能详情。若客户端接受目录，可选解压后的完整文件夹。确认资源文件与 `SKILL.md` 一并保留。 |
| TRAE | 将完整解压目录放到项目内的 `.trae/skills/<Skill 名>/`，重新打开工作区，检查「设置 → 技能与命令」。若已启用 TRAE 的 `.agents` 技能目录，亦可使用 Codex 的项目目录位置。使用界面导入时，确认 ZIP 中的配套脚本已保留。 |

例如，从项目根目录解压 Trend，最终路径为 `.agents/skills/netapp-trend-report-portable/SKILL.md`。若已安装同名 Skill，请先核对来源并备份，在空目录试用新版。

```powershell
Get-FileHash "D:/Downloads/netapp-trend-report-portable.zip" -Algorithm SHA256
Expand-Archive "D:/Downloads/netapp-trend-report-portable.zip" ".agents/skills/netapp-trend-report-portable"
```

安装路径与界面入口参考 [Codex](https://developers.openai.com/api/reference/cli)、[WorkBuddy](https://cloud.tencent.com/document/product/1831/134432) 和 [TRAE](https://docs.trae.cn/ide_skills)。看到 Skill 后，仍要完成对应报表的本机运行准备。

## SAM 报告

按 [SAM 安装指南](Skill中文安装与使用指南.md) 准备 Python 3.14、7-Zip、知识库和私有规则，执行 `setup → doctor → report`。首次 `setup` 需要新建私有工作空间。常规运行可直接告诉 Agent 工作空间、ASUP 批次目录和阈值模式。

> 用 netapp-sam-report-portable，读取指定站点本月的 ASUP，使用默认阈值生成巡检 Excel，列出缺失来源。

## PA 报告

需要 Python、7-Zip、Node.js 和本机有权使用的 `@oai/artifact-tool`。组件由使用者自己的运行环境提供，PA 包不含该组件。7-Zip 可通过 `PA_7ZIP` 指向实际可执行文件。

以下命令从解压后的 PA Skill 目录执行。首次运行会在 `runtime/.local/venv` 创建独立 Python 环境，连接本机已有的 Codex Artifact Tool，再检查 Python、Node.js 和 7-Zip。在已有其他兼容依赖目录时，可加 `--artifact-modules "D:/Runtime/node_modules"`。

```powershell
python -X utf8 -B prepare.py
& "./runtime/.local/venv/Scripts/python.exe" -X utf8 -B runtime/run_pa_report.py --source "D:/Private/PA/Site-A/Batch-01" --site "Site-A" --label "Batch-01" --work-root "D:/Private/PA-Runs"
```

部分 Codex 运行环境也可能没有 Artifact Tool。没有该组件的机器可以导入说明，但当前 PA Excel 生成会在依赖检查处停止。Agent 可依据 `--doctor` 的具体输出定位缺项。首次获得验证版后，按需复制 `runtime/config/project.example.json` 为 `project.local.json`、填写 `reports_root`，并在适用的运行加 `--publish`。有同期 ASUP 时加 `--asup`。每次新运行使用唯一标签。PA 0.2.1 的正式文件名为 `PA_Report_<Site>_<YYYYMMDD>.xlsx`，日期取最晚请求采样结束日（UTC+08:00）。同日已存在时默认停止。历史工作簿可通过实际采样和 SHA-256 登记到 Trend。

> 用 netapp-pa-report-portable，为 Site-A 的这批 PA 归档生成性能 Excel，告诉我实际采样窗口和未知指标。

## Trend 报告

在解压后的 Trend Skill 目录执行：

```powershell
python -X utf8 -B prepare.py --demo demo-01
```

首次运行会创建独立 Python 环境，从 npm 注册表下载并核对 ECharts 5.4.3，以及生成虚构的两期报告。打开 `runtime/outputs/demo-01/index.html` 查看离线演示，另有同名分享 ZIP。使用本地 ECharts 归档时加 `--echarts-archive "D:/Downloads/echarts-5.4.3.tgz"`。重新演示时用新运行 ID。只准备正式运行的依赖时可省略 `--demo`。

正式运行时：

1. 按站点放置 SAM 历史 Excel，例如 `D:/Private/SAM/Site-A/SAM_20261101.xlsx`。保留文件日期和原始工作表。
2. 在 `runtime/config/` 下分别从 `customer.example.json`、`project.example.json`、`inputs.example.json` 复制成对应的 `*.local.json`。填写 SAM 根目录 `sam_root` 与 `sites` 对应关系。包内已有示例指向的 SAM 兼容引擎。
3. 执行 `& "./runtime/.local/venv/Scripts/python.exe" -X utf8 -B runtime/trend.py discover --root "D:/Private/PA-Reports"` 取得路径和 SHA-256。阅读工作簿的采样说明，在 `inputs.local.json` 中填入实际站点、采样月、批次、修订、路径和哈希，把需要的条目 ID 放入 `selected_entries`。
4. 运行 `& "./runtime/.local/venv/Scripts/python.exe" -X utf8 -B runtime/trend.py customer --settings runtime/config/customer.local.json --run-id site-a-202612 --as-of 2026-12-03`。检查四个章节的数据覆盖和下载链接。分享时使用 `runtime/outputs/site-a-202612.zip`，接收者解压后打开 `index.html`。

把真实 ASUP、PA、客户规则、知识库和输出留在私有位置，避免放入公开仓库。若 Agent 只发现 Skill 名称却找不到入口脚本，按上面的目录方式重新导入完整包。
