---
name: netapp-performance-trend-report
description: Generate or update a NetApp ONTAP PA Trend Report from PA workbooks. Generate a local offline multi-site HTML index with independent batch timelines, single-batch values, and same-metric site switching. Also supports batch admission, comparison review, and optional Excel. Use for PA performance trends, not raw PA generation or SAM reports.
---

# Performance Trend Report

Use `$trend-report` when the request includes capacity, device inventory and Case
as chapters in the same customer report.

This is a thin entry into the managed project, not a copied parser.
Current version is `0.4.0-dev`. Use `portal` for the usual local HTML delivery and
share its `index.html` with the accompanying site pages in the same folder.
Use `report` for a standalone multi-batch site or Excel. The legacy `preview` command
builds the earlier single-period HTML and Excel package.

Read [references/data-contract.md](references/data-contract.md) before interpreting metrics.
For comparisons also read project `docs/COMPARISON_CONTRACT.md`.
For implementation, also read project `AGENTS.md` and `docs/ARCHITECTURE.md`.
For HTML/Excel previews read project `docs/PREVIEW.md`; workbook authoring also requires
the available spreadsheet Skill and its bundled Artifact runtime.

Run through `scripts/run.py` relative to this Skill:

```powershell
python "<skill-dir>/scripts/run.py" doctor
python "<skill-dir>/scripts/run.py" discover --root "<private-PA-report-root>"
python "<skill-dir>/scripts/run.py" prepare --run-id "<unique-run-id>"
python "<skill-dir>/scripts/run.py" compare --input-run "<accepted-preparation-run>" --run-id "<unique-id>"
python "<skill-dir>/scripts/run.py" preview --input-run "<accepted-preparation-run>" --comparison-run "<matching-comparison-run>" --run-id "<unique-id>" --node "<bundled-node>" --artifact-runtime "<private-runtime-directory>"
python "<skill-dir>/scripts/run.py" report --input-run "<accepted-preparation-run>" --comparison-run "<matching-batch-comparison-run>" --run-id "<unique-id>" --site "<site>" --node "<bundled-node>" --artifact-runtime "<private-runtime-directory>"
python "<skill-dir>/scripts/run.py" portal --input-run "<accepted-preparation-run>" --comparison-run "<matching-batch-comparison-run>" --run-id "<unique-id>"
```

The launcher resolves the managed project through the installed directory junction.
Private configuration is `config/project.local.json`; copy the example for a new installation.
Discovery lists candidates only; choose inputs in `config/inputs.local.json` explicitly.
For frozen baseline preparation add `--baseline "<baseline-directory>"`.
Read the resulting `.local/runs/<run-id>/QUALITY_SUMMARY.md`.
Use `dataset.json` only with accepted `run.json` and no `failure.json`; partial files are not success.
Existing run directories are never overwritten. Failed runs retain failure evidence.

Preview output is `.local/previews/<id>/index.html` and one HTML/XLSX per site.
It verifies both input manifests, retains full detail and has offline interactive TOP,
object/FG drilldown, nine Excel tabs and source-row evidence. The legacy preview
accepts only single-period baseline evidence. Use the portal for real batch histories.
HTML has one Flexgroup page with parent/member metrics and auxiliary node distribution;
the three canonical layers and nine Excel tabs remain unchanged.
Network defaults to business ports and combined RX+TX/single-direction-speed ratio,
which may exceed 100%. Prefer the enriched PA port-purpose field and retain physical
Role separately; shared business/intercluster ports appear in both filters without
traffic splitting. Purpose-unconfirmed data ports remain unknown. Old Role-only
workbooks retain the legacy classification with its evidence limitation.
The portal places one site dropdown at the left of the shared toolbar on every
site report page, including topic and batch evidence pages. Selecting a different site carries the topic, metric, requested view, range,
Top-N settings, network purpose and cloud command. It opens the target's latest
batch and clears site-specific cluster, search and object selections. Single-batch
sites display single-batch values until an independent batch is added.
IOPS displays as integers, latency as two decimals, throughput above 1000 MiB/s as
GiB/s divided by 1024. Canonical values remain unchanged; Excel includes raw MiB/s
columns beside numeric auto-unit presentation and full metric contracts.
Flag source-confirmed sampling-window imbalance for review, not invented severe grades.
`run.json` generation is pending visual review until every sheet and browser view is
actually inspected. Do not call a successful export a release or native-Excel QA.

Comparison output is `.local/comparisons/<id>/COMPARISON_SUMMARY.md` plus JSON and hashes.
Verify input preparation manifests and quality; do not import failed or partial runs.
Monthly selection refuses ambiguous batches/revisions; `--view batch` compares distinct
same-month windows. Use explicit private `--selection`, `--focus` or `--activity-policy`
when needed. Never silently enable the draft busy-volume thresholds.
Unknown units/identities/versions, gaps, calibration changes and sampling differences
are handled per metric. Descriptive changes are not causal correction or monthly averages.
Unobserved objects are not deleted or confirmed cooled; cloud handles need evidence-backed mapping.

For repeatable synthetic review run project `tools/verify_comparison.py --run-id "<unique-id>"`.
It writes only `.local/synthetic/`; do not create artificial customer history or a second real month.
First-period real runs remain baseline-only even though synthetic two-period examples work.

For the portal, maintain a private catalog with `"view": "batch"`, an explicit
selection, and one revision per site/month/batch. Use the same accepted prepare run
as the input to `compare --view batch` and `portal` or `report`. The output path is
`outputs/<run-id>/`, with visual and SHA evidence in `.local/trend-reports/<run-id>/`.
Use each row's real window in charts and differences. If a source spans months,
retain its registration month and explicitly declare the independently verified
`sampling_months`. Extend the catalog when a new PA arrives and rebuild under new IDs.
Do not append rows directly to the generated workbook. See project `docs/TREND_LAYOUT.md`.
For HTML-only layout review, add `--html-only` and omit the Node/runtime arguments.
Use `portal` for one offline homepage across all admitted sites. It supports sites
with only one batch in the same run as sites with independent multi-batch histories.

Preserve original source files and frozen baselines. New samples, same-month batches
and corrections are different operations; never relabel an old workbook as a new sample.
The next real batch requires the project admission review, not automatic latest-file selection.

Node, volume, network, FlexGroup and FabricPool are the first reporting themes.
Aggregate and protocol data are retained but their deep analysis is deferred;
Zombie is lowest priority. Keep SAM, PA, capacity, Case and inventory unchanged.

Installed Skill and source must not diverge. Future shared placement is `packages/trend`,
with reviewed source-only export. Customer inputs, reports, identities, configuration
and run manifests stay local even for private GitHub repositories.
Ordinary local reporting does not authorize commits, pushes, license selection or publication.
