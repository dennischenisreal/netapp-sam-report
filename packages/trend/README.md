# Performance Trend Report

独立 PA 性能趋势项目，当前版本 **0.4.0-dev**。支持真实批次准入、逐指标比较、
离线多站点首页、单批数值及同指标跨站切换。可另行生成站点 Excel 明细。

## 安装与运行

需要 Python 3.11+，依赖见 `requirements.txt`。
复制 `config/project.example.json` 为 `config/project.local.json`，
复制 `config/inputs.example.json` 为 `config/inputs.local.json`，
填写私有输入路径、site、真实月份、批次、修订和 SHA-256，显式选择输入。
相对路径按配置/清单自身目录解析；`python` 可配置 Skill 使用的解释器。

```powershell
python trend.py doctor
python trend.py discover --root "<private-PA-report-root>"
python trend.py prepare --run-id "<unique-run-id>"
python trend.py compare --input-run "<accepted-preparation-run>" --run-id "<unique-id>"
python trend.py portal --input-run "<accepted-preparation-run>" --comparison-run "<accepted-batch-comparison-run>" --run-id "<unique-id>"
python tools/verify_comparison.py --run-id "<unique-synthetic-id>"
```

首先阅读 `.local/runs/<run-id>/QUALITY_SUMMARY.md`。
通过检查后才有规范化数据、字段字典、批次注册、源说明和运行哈希。
数据与比对证据保存在本项目 `.local`。HTML 门户输出到 `outputs/<run-id>/index.html`，拒绝覆盖旧运行。
使用冻结基线时增加 `--baseline "<baseline-directory>"`。
发现文件不会修改选择，也不根据文件修改时间推定月份。

比较入口核验旧prepare输出哈希和质量证据，保存到 `.local/comparisons/<id>/`；
先读 `COMPARISON_SUMMARY.md`。多期可重复提供 `--input-run`。
月视图遇到多批次/修订须 `--selection` 显式选择；同月不同窗口使用 `--view batch`。
只有一期真实数据仍为基线，不因比较引擎可用而制造环比。
合成验证及示例只放 `.local/synthetic/`，不导入客户历史。

## 本地 Skill

四章统一客户报告使用 `$trend-report`。从包根目录复制 `config/customer.example.json`
为 `config/customer.local.json`，填写 SAM 工作簿位置、站点映射和已准入的 PA 清单。
示例配置指向随包验证的 `sam_engine/` 兼容源码，已有独立维护区可在本地配置中指定。
用 `npm pack echarts@5.4.3` 下载并解压至配置指定路径，保留 `package/dist`、
`LICENSE` 和 `NOTICE`。运行命令如下。

```powershell
python -m pip install -r requirements.txt
python trend.py customer --settings config/customer.local.json --run-id "<unique-id>" --as-of YYYY-MM-DD
python tools/verify_customer.py --sam-code sam_engine --echarts-package .local/echarts-5.4.3/package
```

输出离线首页、站点章节、各章 Excel 和同名分享 ZIP。解压 ZIP 后打开 `index.html`。
默认的客户 Excel 生成仅使用 Python 依赖。需要原有 Artifact Tool 样式时，在本地
配置中同时提供 `node` 和 `artifact_runtime`。具体操作及各章口径见
[`skills/trend-report/references/customer-report.md`](skills/trend-report/references/customer-report.md)。

Windows 下在完整项目解压后执行 `tools/install_skill.ps1`。
默认注册 `netapp-performance-trend-report`，加 `-Name trend-report` 注册四章 Skill，
通过目录联接指向唯一维护源，
遇到同名冲突停止，不复制第二份解析代码。单独 Skill 文件夹不是完整安装包。
日常入口为 `doctor`、`discover`、`prepare`、`compare` 和 `portal`。单站可使用 `report`。
首月预览运行方法与Artifact运行时要求见 `docs/PREVIEW.md`，不依赖在线图表服务。

## 文档与边界

- `docs/ARCHITECTURE.md`：未来 `packages/trend`、月度流程和分发边界。
- `docs/CANONICAL_SCHEMA.md`：已实现的数据模型、缺测和受控身份映射。
- `docs/COMPARISON_CONTRACT.md`：比较准入、原因码、榜单与待评审门槛。
- `docs/PREVIEW.md`：同源HTML/Excel、离线交互、预览与视觉检查。
- `docs/TREND_LAYOUT.md`：每月多批次时间轴、专题小图、用途补证及后续预测边界。
- `skills/netapp-performance-trend-report/references/data-contract.md`：指标解释限制。
- `tools/check_export.py`：本地精确源码清单检查，不上传或暂存。

首版主题：节点、热点卷/操作结构、网络、FG 均衡、FabricPool 延迟/吞吐/IOPS，
以及总览与采样。PUT 不能证明冷数据下沉，云端延迟待校准。
Aggregate/协议深化和跨报告关联后置，Zombie 最后。

现有本地项目计划、提示词、基线评估仍在 `docs/PROJECT_PLAN.md`、
`docs/PROMPTS.md`、`docs/CURRENT_STATUS.md`，它们是私有评审材料，不随源码共享。
未来第二批先准入，不用改月份的方式伪造新采样。
客户文件、配置、历史、运行和评审记录一律本地保存；公开分发前仍需隐私审查、
维护者选择许可证和独立发布验收。目前没有生成安装 ZIP 或同步 GitHub。
