# Interpretation contract

Each observation inherits site, YYYYMM period, batch ID, revision, schema,
source SHA/sheet/row, object identity, requested window and source versions.
Each metric retains raw value, numeric value or null, unit, missing reason,
metric-specific valid minutes, denominator status and calibration state.
Unknown source software/calculation versions stay unknown.

- True zero is not missing. Absent columns, source N/A and blank cells remain distinct.
- General coverage or shortest error duration is not a metric-specific denominator.
- Requested windows and row-level valid bounds do not prove every metric shares them.
- CPU/latency P95 describes interval statistics, not per-operation latency.
- Root volumes are retained but excluded from business hotspot eligibility.
- FlexGroup members, groups and hosting-node distributions are separate layers.
  Group linkage uses source parent IDs, not names alone. Received members are not a configuration inventory.
- Port RX/TX and combined full-duplex utilization differ. Error categories can overlap;
  do not sum them or derive per-counter rates without precise denominators.
- FabricPool PUT is cloud writing related to tiering, not confirmed cold-data tiering,
  monthly transfer, billing traffic or net reclaimed space.
- PUT, GET and GET_MULTIRANGE stay separate. Cloud latency awaits same-window calibration.
- Cloud handles/PA instances are batch-local unless an evidence-backed mapping is approved.
  No nonzero activity observed is unknown/N/A, not zero and not proof of no configuration.
- Workbooks are short-window samples, not monthly statistics. Different sites may overlap.
  Do not add sites or noncoincident peaks, or average unweighted latency.

Step 1 prepares observations; Step 2 now implements per-metric comparison eligibility,
gap handling, latest/historical/warming/focus views and isolated synthetic validation.
Busy-volume thresholds remain unapproved by default; a candidate hint is not a confirmed classification.
Comparison interpretation: project `docs/COMPARISON_CONTRACT.md`.
The offline portal displays admitted one-batch baselines and multi-batch histories.
FabricPool batch-max statistics are computed per command and metric. Different rows
may supply each batch maximum. Check the source row before discussing an individual
backend.
Full canonical field definitions and mapping format: project `docs/CANONICAL_SCHEMA.md`.
