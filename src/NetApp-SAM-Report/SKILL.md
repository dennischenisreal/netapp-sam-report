---
name: "NetApp-SAM-Report"
description: "Orchestrate six ASUP analysis modules and assemble the SAM Excel report."
---

# NetApp-SAM-Report

## 正式报告只交付 Excel

通过 Skill 生成正式报告时，先在项目的本地工作目录创建独立暂存根。使用 `sam.py report <日志目录> --output <暂存根>`，或向 `process_directory` 显式传入 `output_path`，照常完成六模块、工作表和覆盖核验。生成的运行记录、覆盖记录和日志留在本地工作目录。

验收后，只把本次生成的 Excel 按现有站点名称复制到配置的 `reports_root`。保留同名已有报告，核对复制前后的 SHA-256，并确认正式目录本次新增文件只有 `.xlsx`。直接运行下面的兼容命令会在输出旁写入运行和覆盖记录。

Entry: `run.py <input-directory> [--interactive]`. Dependencies are pinned in the project requirements.

This is an unpublished shared candidate, not an installed production Skill. Select SAM_PROJECT_ROOT, SAM_PROJECT_CONFIG and SAM_SHARED_SKILL_DIR explicitly. Use only local private rules and a selected knowledge base; never infer customer identity from archive filenames.

Keep all six modules, 25 final sheets with complete firmware sources and fourteen checks. Only genuinely absent firmware source categories may omit their corresponding sheet; corruption and parsing failures must remain errors.

Default thresholds remain unchanged. Request custom thresholds explicitly. Check13 uses strictly more than 120 days; FlexGroup Convert is advisory only. Unknown capacity is not zero. Preserve full cluster/SVM/volume identity, original volume names, units, provenance and coverage warnings.

Children: 1-netapp-controller-eos-ma, 2-netapp-capacity-aggr-vol-fg, 3-jv-case, 4-netapp-firmware-shelf-io-sp, 5-netapp-network-ems, 6-best-practice-check.

Keep original ASUP, knowledge files and reports unchanged. Outputs and run evidence stay outside source control; do not deploy, commit, connect or publish automatically. See the project README and docs/architecture.md for configuration and installation limits.
