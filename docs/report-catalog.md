# 报告与分发维护

| 报告 | GitHub 源码 | 分发候选 |
| --- | --- | --- |
| SAM | [src](../src/) | [原有 Skill ZIP](../distribution/netapp-sam-report-portable.zip) |
| PA | [packages/pa](../packages/pa/) | [可导入 Skill ZIP](../distribution/pa/netapp-pa-report-portable.zip)，同时保留 0.1.1、0.2.0、0.2.1 源码 ZIP，新增 [0.2.2 源码 ZIP](../distribution/pa/netapp-pa-report-0.2.2-source.zip) |
| Trend | [packages/trend](../packages/trend/) | [可导入 Skill ZIP](../distribution/trend/netapp-trend-report-portable.zip) |

首次安装见 [中文指南](install-zh.md)。三类报表分别使用各自的解析器和版本。Trend 从既有 SAM/PA Excel 读入，对站点、日期、采样窗口和可比性做检查。

维护者在同一个仓库管理接口和分发物。业务代码依照 [维护边界](maintenance-boundary.md) 更新。PA 与 Trend 的 ZIP 由 `python -B tools/package_report_skills.py --output .local/skill-build` 构建，读取根 `package-manifest.json` 中经过审查的文件及哈希。分别从 `packaging/skills/` 取入口，保留业务源码在 ZIP 的 `runtime/` 下。输出目录必须尚未存在。源文件变化时先审查并更新清单，再重建、验收、更新分发包和校验和。SAM 原有固定载荷有独立的历史记录与校验和。

审查分发文件时应保留独立安装、报告口径、合成数据和明确的依赖要求。真实客户数据、私有配置、缓存和运行证据留在本机。许可证、正式 Release 及生产部署由维护者另行决定。

## 2026-12-03 分发验收

| 检查 | 在 Windows 隔离目录实测 |
| --- | --- |
| 包格式 | 三个 ZIP 中的 Skill 均通过技能元数据验证，SHA-256 与分发清单一致。 |
| SAM | 解压并复制到独立项目的技能目录，执行 setup、doctor 和 report。虚构 ASUP 生成 25 页；另通过 38 项源码单测和完整来源场景的 57 项断言。 |
| PA | 从解压目录调用真实入口，doctor 找到 7-Zip、Node 和已有 Codex Artifact Tool；88 项单测中 87 项通过、1 项跳过。本轮未以真实 PA 归档验证完整导出。 |
| Trend | 从解压目录生成虚构两期 SAM/PA 的四章 HTML/Excel 和分享 ZIP，通过 63 项比较检查。 |

客户端 UI 导入、自动触发和新电脑依赖部署尚待实机验收。

### 首次运行入口

- 在带空格和中文的 Windows 临时目录解压新版 PA 包。由 `prepare.py` 创建新虚拟环境、连接本机已有的 Codex Artifact Tool，真实 PA 入口通过预检。缺少组件时给出可操作的错误。
- Trend 在新虚拟环境中使用在线下载的 ECharts 完成两期演示。另验证了本地图表归档、错误哈希和不合法运行 ID。
- 首次运行脚本只写当前 Skill 的运行目录。PA 仍需要本机提供 Artifact Tool，三种客户端内的发现与自动触发仍需实机验证。

### 2026-12-04 整合验收

- PA 0.2.1 分发源码运行 104 项单测，103 项通过、1 项跳过。本轮 Windows 运行环境缺少可用的 Artifact Tool，使用既有已验收工作簿和源码指纹核验输出兼容性，新机现场导出仍需装有该组件。
- Trend 完成虚构双期四章交付、63 项比较检查及跨年采样日期检查。使用隔离目录验证历史版与 0.2.1 工作簿共同准入，包含没有 FlexGroup 成员的批次。
- SAM 保留原安装包，现有源码通过 38 项单测。三个客户端内的发现和自动触发待实机验证。
