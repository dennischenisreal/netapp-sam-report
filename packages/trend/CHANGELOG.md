# Changelog

## Unreleased

- Admit PA workbooks that omit both FlexGroup summary tables when the member table is present and empty.

- Show the customer PA header while the browser unpacks the compressed trend data.
- Include the capacity sampling year with month or day precision and verify
  ordering across December and January.

## 0.4.0-dev — 2026-12-01

- Offline multi-site PA portal with independent sample calendars and single-batch baselines.
- Carry topic, metric, view and portable filters across sites. Open each destination at its latest sample.
- Separate FabricPool command rankings and batch maxima from individual backend observations.
- Show elapsed time in comparison rankings and a common 0–100% baseline for CPU ratio charts.

## 0.3.2-dev — 2026-11-29

- Retain module, metric and portable filters when switching sites; reset site-scoped identities/search.
- Read enriched PA port purpose separately from physical ASUP Role; shared ports support multiple filters.
- Show integer IOPS, two-decimal latency and auto-unit throughput (>1000 MiB/s divided by 1024).
- Keep canonical metrics unchanged; numeric Excel display columns retain separate raw MiB/s evidence.
- Explain CPU counter-weighted mean, duration-weighted nearest-rank P95 and native interval peak.
- Preserve frozen first baseline; corrected inputs are same-batch revisions, not new observations.
- Include enriched purpose and physical Role changes in comparison configuration warnings.

## 0.3.1-dev — 2026-11-27

- Network HTML defaults to combined mean bandwidth ratio and ASUP data role, with explicit unknown/intercluster evidence limits.
- Unified Flexgroup HTML parent/member drilldown, source imbalance flags and optional hosting-node distribution.
- Clarified duration-weighted interval CPU P95 and full-duplex bandwidth denominator without recalculating source metrics.
- Preserved canonical data, comparison rules and nine-tab Excel layout; documented future twice-monthly presentation and deferred forecasting.

## 0.3.0-dev — 2026-11-25

- Step 3 independent single-period preview command with verified preparation/comparison provenance.
- Shared presentation model, offline entry/site HTML, filters, TOP, pagination and ID-based FG drilldown.
- Artifact Tool workbooks with nine tabs, native chart/filter/freeze panes and full numeric detail.
- Source rows, hashes, missing reasons, valid-minute/calibration evidence retained; saved-cell validation.
- No production publishing, two-period report delivery, schema/adapter change or baseline rewrite.

## 0.2.0-dev — 2026-11-25

- Step 2 per-metric comparison eligibility, missing calendar points, batch/revision selection and provenance.
- Separate absolute, relative and percentage-point changes; no inferred zeros or causal correction.
- Latest/historical TOP, focus series, warming views and unapproved activity-policy review.
- Evidence-only cloud identity, threshold/version/calibration gates and module-specific warnings.
- Repeatable isolated synthetic verification and real baseline-only regression.
- Canonical schema and PA adapter unchanged; no frozen history rewrite, HTML/Excel or release.

## 0.1.0-dev — 2026-11-25

- Step 1: header-based PA Excel adapter and canonical schema 1.0.0.
- Explicit private monthly selections, hashes, batch/revision identities and quality evidence.
- Independent development Skill linked to managed source.
- Documented future `packages/trend` boundary and exact source export allowlist.
- No comparisons, HTML/Excel generation, production release or GitHub synchronization yet.
