# Customer report integration

- Capacity and Inode use the maintained SAM history selection. Device inventory
  uses the latest eligible Controller Report. Case uses the selected report's
  valid hardware/software Case rows for the report year. Device lifecycle status
  uses the report's as-of date. Missing source date fields stay unknown.
  The hardware EOS alert shows both expired dates and dates from the as-of date
  through day 365, inclusive. Compare SAM's controller dates with the configured
  local hardware EOS reference by exact normalized model or a reviewed alias.
  Record missing dates and conflicts in the full inventory reconciliation.
  Use the reconciliation for both report formats, including the EOS chart and workbook summary.
- PA uses actual request windows, source hashes, per-metric compatibility, and
  independent site histories. Retain single-batch views, missing observations and
  cloud identity and calibration limits. See the PA skill's data contract.
- The shared identity is the reviewed site mapping in the private config.
  Keep SAM and PA dates and coverage visible. Linking names alone at cluster,
  node, or volume scope does not prove identity or sampling equivalence.
- Each available chapter provides HTML and a companion Excel workbook.
  The PA workbook presents core metrics, differences and eligibility by object
  and batch. The PA HTML additionally preserves full metric and row evidence.
  Order the chapters as capacity, performance, inventory and Case. Provide
  a site directory with chapter availability and sampling coverage. Use the
  distinct Cluster Name values and count HA sets as two unique controller
  serials within the same cluster. Show the cluster and HA counts separately.
  Identify any leftover controllers and show an unknown count if source
  identity cannot be established.
  Use the chapter links as the homepage actions and offer a discreet Excel download
  in each available chapter. Workbooks include site, chapter, actual latest
  sample date or month, and report date in their names. Unknown sampling
  precision stays as recorded. Put the site picker at the left of every
  chapter header, including status pages for missing input, and retain the PA
  topic and metric when switching performance sites.
- Put the latest capacity overview before the charts, then show cluster and
  volume trends. Calculate site usage from summed Controller Capacity rows.
  Highlight cluster rows whose unrounded capacity usage exceeds 80%.
  Present Volume List allocated and used figures separately. Use the same set
  of fully observed volumes for both sums and show its coverage. Rank positive
  used-TB changes between the latest two selected SAM periods, using a stable
  controller set for each cluster and Cluster + SVM + Volume for each volume.
  Leave missing observations empty and suppress a volume change when the two
  lists are identical and independent sampling cannot be verified.
  Keep the overview and both capacity lists available in Excel.
- Use the shared chart styles in all four chapters. The local ECharts
  distribution provides the same chart UI for capacity and performance.
  In the customer PA charts, use the same solid line and hollow markers as
  capacity. Use lighter lines for descriptive-only segments and label their
  qualification in the key and tooltip. Keep gaps and independent observations.
  Retain PA sampling times and drilldown. Use the package
  recorded in the private config. For a clean
  environment, obtain Apache ECharts 5.4.3 with `npm pack echarts@5.4.3` and
  extract `package/dist/echarts.min.js`, `package/LICENSE`, and `package/NOTICE`.
  The generator verifies the expected script checksum.
- Input/output evidence stays local under `.local/customer-reports/<run-id>`.
  SAM copies, timestamps and hashes are captured before period selection.
  A read or format failure aborts the run instead of falling back to older
  workbooks. The completed output is validated and zipped next to its folder.
  Source and historical reports are retained. For a new session, report the new
  output directory rather than replacing a previous version.
