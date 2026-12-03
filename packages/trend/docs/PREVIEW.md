# Baseline preview

`preview` is the independent Step 3 development presentation layer. It accepts one
accepted preparation run and its exact accepted baseline-only comparison run.
Multi-period presentation belongs to the later real-sample admission/review stage;
the comparison engine itself already supports multiple periods.

```powershell
python trend.py preview --input-run "<accepted-preparation-run>" --comparison-run "<matching-comparison-run>" --run-id "<unique-id>" --node "<bundled-node-executable>" --artifact-runtime "<private-runtime-directory>"
```

Alternatively set `TREND_NODE` and `TREND_ARTIFACT_RUNTIME`. The private runtime
directory must contain a `node_modules` symlink/junction to the bundled workspace
Node packages supplied by the dependency loader. The builder resolves the public
`@oai/artifact-tool` entry from there. It does not install packages, copy bundled
dependencies, or write into the dependency directory. Node and Artifact Tool are
authoring dependencies in addition to the Python read/validation requirements.
Do not silently fall back to another workbook writer. Record the actual available
runtime version when validating a new environment.

## Outputs and interpretation

Output is `.local/previews/<unique-id>/`. Existing directories are refused.
Failure leaves `failure.json`; partial HTML or XLSX is not a successful preview.
`run.json` hashes shared model, outputs, renders, validation and presentation source.
Initially its status is `preview_generated_pending_visual_review`, not release approval.

- `index.html`: site selection without cross-site performance totals.
- One self-contained offline HTML per site. No CDN, fetch or external chart assets.
- One nine-tab XLSX per site, from the same shared presentation model.
- `report_model.json`: all first-version object rows and complete metric contracts.
- `validation.json`: saved workbook cells and embedded HTML records checked against
  the shared model. This is distinct from visual and source-data verification.
- `qa/`: Artifact Tool renders of every tab, inspect records and browser evidence.

HTML TOP is interactive; full tables are paginated, not truncated. Root volumes stay
in full detail and out of business TOP. Each object drawer contains all metrics,
source fields, exact source row/SHA and requested window. FG links use canonical IDs.
Metric valid bounds are not inferred from row-level valid bounds.

FabricPool charts select PUT, GET or GET_MULTIRANGE separately. Placeholder rows stay
unknown with unavailable metrics. Cloud latency retains its calibration limitation.
Excel is a static run snapshot with editable native chart source, not a watcher or
an automatic new-file ingestion workbook. Numeric cells remain numeric; missing
values use `n.a.`. Dates display the source UTC+08:00 clock. Long technical identities
and per-metric contract JSON are retained in detail cells for the editing/formula bar;
visible business columns are not replaced by those serialized fields.

## Review gates

1. Verify input hashes and baseline-only mode; reject mismatched comparison evidence.
2. Compare all shared detail values with accepted canonical records. Check counts,
   missing versus zero, root eligibility, FG relations and separate cloud commands.
3. Recalculate, inspect and export with Artifact Tool. Validate all saved table cells,
   sheet order, numeric/date types, filters/frozen headers and native chart.
4. Render every sheet. Review actual browser pages, object/FG links, all site variants,
   search/filter/TOP/pagination, small viewport, long names and empty-data states.
   Verify offline behavior and no external requests.
5. Record fixes/remaining limits and user-facing review paths privately.

Passing a preview gate does not approve source release, vendor calibration, production
publication, a new activity threshold, or real multi-period identity mapping.

## Review revision (0.3.2-dev)

Site switches carry the current module, TOP metric/count, network purpose,
FabricPool command and Flexgroup observation/member metric in an allowlisted URL
fragment. Cluster, search, page and selected object are site-scoped and reset.
The destination restores valid state on refresh; malformed state falls back safely.

The enriched PA `端口用途` is now authoritative when present. `ASUP 物理 Role`
remains distinct. Shared ports can match business and intercluster filters;
these are overlapping views of total port traffic, not traffic allocations.
`data（用途未确认）` matches unknown, not business. Legacy Role-only inputs keep
the previous fallback; neither names nor physical data Role prove intercluster use.
The ASUP configuration timestamp and source remain visible as noncoincident evidence.

HTML IOPS uses integer display, latency exactly two decimals, throughput exactly
two decimals and switches only when the unrounded source exceeds 1000 MiB/s,
dividing by 1024 for GiB/s (exactly 1000 stays MiB/s). Bar lengths and rankings
use unrounded canonical MiB/s. Excel numeric auto-unit columns use matching per-cell
unit suffixes and preserve numeric source MiB/s in separately labelled raw columns.
Excel auto-unit columns mix units for reading; native sorting/formulas must use the
uniform raw MiB/s columns instead, not the auto-unit numbers.
All other numeric evidence remains unrounded; metric JSON now includes original values.
Small nonzero latency can display 0.00; missing stays n.a. Format is not data rounding.

Corrected workbooks are archived and registered as same-batch revision 2, not a second
sample. Original frozen baselines and accepted runs are not overwritten.

CPU mean is `sum(delta busy)/sum(delta elapsed)*100%`; CPU P95 sorts valid interval
means and accumulates interval seconds until 95% (nearest rank, no interpolation);
peak is the maximum native interval mean. Counter elapsed weighting and wall-clock
duration weighting are distinct and should not be silently equated.

## Earlier HTML review revision (0.3.1-dev)

Network starts with `combined_utilization_mean` and the ASUP `data` role. Its mean
ratio is source `(RX+TX) bit/s / single-direction speed`, not a division by twice
the speed. Direction means/peaks remain visible. Physical Role is snapshot evidence,
not a LIF service classification; an empty intercluster view means no explicit
evidence, not no intercluster configuration. Unknown/management/all remain selectable.

Three FG canonical tables now share one HTML `Flexgroup` navigation. The parent
list includes logical-volume IO/IOPS/latency and common-window distribution evidence;
selection shows all linked constituents and optionally node-normalized distribution.
Parent performance is read from the logical-volume source, never an unweighted
member latency average. Source imbalance marks are review priorities, not a newly
approved severe grade; low load/insufficient evidence remain distinct.
The three canonical tables, shared metric model and nine Excel tabs are unchanged.

CPU interval P95 is the source duration-weighted nearest-rank percentile of interval
means, not the mean after discarding the highest 5% or a request percentile.
Future twice-monthly timeline and forecasting boundaries: `TREND_LAYOUT.md`.
