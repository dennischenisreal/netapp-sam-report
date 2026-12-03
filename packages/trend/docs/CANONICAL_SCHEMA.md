# Canonical schema 1.0.0

Current package `0.3.0-dev`, adapter `pa-workbook/1.0.0`. These versions do not identify
the upstream PA calculation or vendor calibration, which remain unknown.

## Input selection

Catalog version `1.0` has `entries` and `selected_entries`. Each entry requires
`entry_id`, `site`, `period` (YYYYMM), `batch_id`, positive integer `revision`,
`path`, `expected_sha256`. Paths resolve relative to the catalog.
Select one batch/revision per site/period for the monthly view. Other catalog
entries remain available for a later explicit run, never chosen by file mtime.
Different months may be selected together; Step 1 still makes no comparisons.
The separate Step 2 command consumes accepted prepared runs under the same schema;
see `COMPARISON_CONTRACT.md`. Historical prepared output is not rewritten.
Matching source hashes cannot count as independent observations.

Schema changes increment `SCHEMA_VERSION`; metric/header semantic changes also
increment `ADAPTER_VERSION`. Preserve the raw workbook so reprocessing uses a new run.

## Observation fields

| Field | Meaning |
|---|---|
| schema_version | Canonical structure version |
| site / period / batch_id / revision | Explicit selected sampling identity |
| object_type | Node, logical volume, FG member/group/node, network, cloud, retained tables |
| object_id / source_object_id | Canonical identity and original source identity |
| identity_status / identity_evidence | Source resource ID, resolved parent/node, batch-local or approved mapping |
| parent_id / hosting_node_id | Separate FG linkage; not a separate inventory total |
| source | Entry ID, workbook SHA, sheet, actual row/header row, schema fingerprint |
| window | Requested start/end +08:00, sample date, row-level source valid bounds, linkage origin |
| versions | Adapter and explicit unknown upstream calculation/software versions |
| observation_state | Observed, unconfirmed cloud activity, or no nonzero activity observed |
| business_hotspot_eligible | Only logical volumes whose declared type is not a root volume |
| source_thresholds | Explicit source CPU threshold and pointer to preserved source notes |
| source_values | All named original fields, including unknown/deferred fields |
| metrics | Canonical names from field_dictionary.json |

Each metric contains `raw`, `value`, `unit`, `missing_reason`, `source_header`,
`valid_minutes`, `duration_header`, `duration_missing_reason`, `valid_start`,
`valid_end`, `bounds_status`, `calibration_status`.
Metric valid bounds are unknown unless independently declared. An overall row
effective start/end is kept in `window`, not silently copied into every metric.
Numeric strings are not silently coerced. Real zero stays numeric zero.

Missing codes include `column_absent`, `source_na`, `blank_source`,
`non_numeric_source`, `non_finite_source`, `no_nonzero_activity_observed`.
Duration unknown is explicitly `metric_specific_duration_not_declared`.
Required identity/window/column errors reject the run. Optional absent metric columns
warn and produce nulls. Unknown fields are preserved with warnings.
No table rows or unknown fields may be silently dropped to pass the gate.
Singleton title/note rows are preserved as `annotations` in the batch table registry,
separately from object records.

## Optional reviewed identity map

Private `identity_map` configuration points to a JSON file:

```json
{
  "mapping_version": "1.0",
  "entries": [
    {
      "site": "EXAMPLE-SITE",
      "table": "fabricpool",
      "source_id": "batch-local:EXAMPLE",
      "target_id": "reviewed-backend:EXAMPLE",
      "evidence": "Reviewed identity evidence reference; not numeric handle alone",
      "confirmed_by": "Reviewer"
    }
  ]
}
```

Maps are optional and never generated automatically. Duplicate source mappings or
within-table target collisions reject the input. Mapping cannot imply latency calibration.
Cloud source IDs include input SHA, batch and row, so they do not accidentally
connect different periods. All mapping evidence remains private.

## Output contract

`.local/runs/<unique-id>/` contains accepted `dataset.json`, `batch_registry.json`,
`field_dictionary.json`, `source_notes.json`, `quality.json`, `QUALITY_SUMMARY.md`,
`run.json`. The manifest hashes inputs/configuration, code and outputs.
Failed processing retains `failure.json` and any quality evidence; a failed run is
not accepted. The output directory must not already exist. No production publication.
