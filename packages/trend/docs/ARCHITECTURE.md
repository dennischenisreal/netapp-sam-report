# Package boundary and monthly workflow

## Shared repository layout

Recommended future placement in the existing SAM suite:

```text
src/                         existing SAM and capacity/Case implementation
packages/pa/                 existing independent PA package
packages/trend/              this independent Performance Trend package
  trend.py
  src/netapp_trend/
  skills/netapp-performance-trend-report/
  config/*.example.json
  docs/
  tools/
```

Do not move SAM or PA, or combine their parsers in this phase. Trend owns ingestion,
canonical observations, comparisons and report presentation, not PA counter decoding.
The installed Skill is a junction to managed source, avoiding two editable copies.
Use a separate package version, CLI, private runtime and release gate.
Keep existing capacity/Case trend entry points intact; do not broadly rename that Skill.

## Monthly lifecycle

1. Generate each site's SAM and PA separately using their existing tools.
2. Archive new PA workbooks with hashes and sampling evidence; do not replace history.
3. Discover candidates, explicitly register site/period/batch/revision and selections.
4. Prepare canonical observations and review the quality summary.
5. Later stages assess comparison eligibility and generate independent HTML + Excel.
6. Review the report and publish a versioned independent output only after approval.

Current support: backwards-compatible Excel adapter using header signatures,
including three FlexGroup sections. When PA exposes a reviewed versioned
`report_model.json` with run evidence, add another adapter to the same canonical
contract. Excel cell coordinates are not a permanent inter-package API.
SAM configuration/capacity adapters and cross-report joins are deferred.

The development package now also implements Step 2 comparisons under
`docs/COMPARISON_CONTRACT.md`, with per-metric gates and scoped ranking views.
Comparison evidence is private under `.local/comparisons`; isolated synthetic
verification goes under `.local/synthetic`, never customer history.

Step 3 baseline-only presentation uses `preview_model.py` for both self-contained
offline HTML and Artifact Tool Excel. All site records remain available behind
TOP/pagination, with per-object source/metric contracts. See `PREVIEW.md` for runtime,
validation and review gates. This does not upgrade the package to a production release.

## Source versus private data

Source is edited in one managed local project; GitHub is a reviewed source mirror.
Never synchronize customer workbooks, snapshots, baselines, private configuration,
catalogs, identities, run outputs or evidence, even to a private repository.
An ignore file is not an export policy. `config/export-allowlist.json` is an exact
file list; `tools/check_export.py` checks paths and obvious personal/customer tokens.
This check is a guard, not a complete privacy or license audit.
No tool here commits, pushes, changes repository visibility or publishes artifacts.
Before broad redistribution the maintainer must decide repository licensing.

## Delivery gates

- Step 1: adapter, data contract, selected batches, quality evidence (development).
- Step 2: comparison engine and isolated synthetic boundary validation.
- Step 3: offline HTML/Excel baseline preview and visual QA.
- Step 4: four-site regression, package/release validation, approved source export.
- Step 5: real second-batch admission by actual sampling period.
- Step 6: real two-period trends, effect review and monthly handover.

Before admission to GitHub, add portable synthetic fixtures/regression validation
for the delivered reporting package. The private real baseline is never a public fixture.
Do not describe the current development package as a completed Trend Report.
