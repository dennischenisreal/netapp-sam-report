# NetApp Report Skills

用本地 NetApp ONTAP 日志生成巡检和性能 Excel，再把多期 Excel 汇总成可以离线打开的趋势报告。适合存储运维工程师按站点做巡检、性能采样和趋势复盘。

| 你手上的文件 | 选用 Skill | 得到的报告 | 下载 |
| --- | --- | --- | --- |
| ONTAP ASUP `.7z`，以及适用的知识库 | `netapp-sam-report-portable` | 配置、容量、固件、网络/EMS、Case 和最佳实践巡检 Excel，完整来源时 25 个工作表 | [SAM Skill ZIP](distribution/netapp-sam-report-portable.zip?raw=true) |
| 同站点、同批次的 Performance Archive `.7z` | `netapp-pa-report-portable` | 0.2.2 九页性能 Excel，卷峰值使用原生 1 分钟 Workload，覆盖节点、卷、网络、协议和 FabricPool，可用同期 ASUP 补充端口角色 | [PA 0.2.2 源码 ZIP](distribution/pa/netapp-pa-report-0.2.2-source.zip?raw=true) |
| 已生成的多期 SAM 和 PA Excel | `netapp-trend-report-portable` | 容量、性能、设备盘点、Case 四章的离线 HTML，分章 Excel 与分享 ZIP | [Trend Skill ZIP](distribution/trend/netapp-trend-report-portable.zip?raw=true) |

三个 Skill 可独立使用。手上已有历史 Excel 时，可直接安装 Trend。趋势报告按实际采样日期与可比范围展示，只有一期时可作为基线。

## 第一次使用

1. 下载表中的 **Skill ZIP**，核对 [SAM SHA-256](distribution/SHA256SUMS.txt)、[PA SHA-256](distribution/pa/SHA256SUMS.txt) 或 [Trend SHA-256](distribution/trend/SHA256SUMS.txt)。GitHub 的 **Code → Download ZIP** 提供维护用的完整仓库源码。
2. 按 [安装与首次运行](docs/install-zh.md) 把完整 Skill 文件夹导入 Codex、WorkBuddy 或 TRAE，再按对应步骤准备本机依赖。
3. 在新对话里指定 Skill 和本地输入路径。PA 和 Trend 分发包提供 `prepare.py`。想先看效果时，在 Trend 解压目录运行 `python prepare.py --demo demo-01`，首次联网准备依赖后会生成离线演示。SAM 可先看 [虚构样板](examples/SAM报告样板.md)。

> 用 netapp-trend-report-portable，读取这两个目录的历史 SAM 和 PA Excel，按站点生成离线趋势报告。给我首页、分享 ZIP 和数据缺口。

### 使用环境

| 报告 | 首次运行需要 |
| --- | --- |
| SAM | Windows 验证环境、Python 3.14、7-Zip、按照约定准备的本地知识库和客户规则 |
| PA | Python、7-Zip、Node.js，以及可用的 `@oai/artifact-tool`。已验证 Codex 本机提供该组件的环境；WorkBuddy 和 TRAE 使用 PA 时也要能调用同样的本机运行依赖 |
| Trend | Python 3.11+、本地 ECharts 5.4.3 和已准备的 SAM/PA 工作簿及站点配置 |

分发包为候选版。验证覆盖 Windows 上的隔离解压、CLI 和合成数据；三款客户端内的实际上传、技能发现和自动触发需要按客户端版本确认。原始日志、知识库和运行证据请留在私有目录。报告由本机脚本生成，Agent 对话和附件的处理范围由各客户端与组织设置决定。

## 开发与维护

- [SAM 安装与知识库](docs/Skill中文安装与使用指南.md) · [源码体验](docs/quick-start-zh.md)
- [PA 源码与报告口径](packages/pa/README.md) · [PA 虚构样板](examples/PA报告样板.md)
- [Trend 源码与趋势口径](packages/trend/README.md)
- [报告目录与维护边界](docs/report-catalog.md) · [变更记录](CHANGELOG.md) · [安全说明](docs/security.md)

项目公开可查看。仓库尚未选定开源许可证，团队使用或再分发前请与维护者确认授权。
