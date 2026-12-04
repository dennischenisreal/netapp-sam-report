---
name: trend-report
description: Generate or update the local NetApp customer Trend Report with capacity, device inventory, Case analysis, and PA performance. Use for a shared multi-site HTML index and Excel downloads from existing SAM/PA workbooks.
---

# Trend Report

Use the Trend package that contains this skill. On Windows the installed
directory can be a junction to the package's `skills/trend-report`.
The unified command calls the maintained SAM generators and PA engine. It does not
require the user to request four separate reports.

1. Read [the operating and interpretation notes](references/customer-report.md).
2. Check the SAM root and run PA `discover`. Compare the discovered PA filenames,
   hashes and source sample windows with the catalog referenced by
   `config/customer.local.json`. Register only newly verified batches or revisions.
   Keep previous accepted batches selected for the site's history. Check that
   the SAM/PA alias mapping is correct if a site name was added or changed.
3. Invoke the following from the project, using the bundled Python recorded by
   the PA project's local config and a new versioned run ID:

   ```powershell
   python trend.py customer --settings config/customer.local.json --run-id <new-run-id> --as-of YYYY-MM-DD
   ```

   Use the requested report date, or the current client-local date. If PA files
   have not changed for a site, reuse its accepted history and show the actual
   last sample. A report refresh does not create a PA observation.
4. Verify the index and each generated HTML/Excel pair using the local run manifest.
   Check the PA comparisons and missing-input notices. Confirm the PA first
   chart appears after the page loads its compressed data. If capacity history
   spans years, verify the displayed years and the order across December and
   January. Confirm the HTML opens
   offline, the homepage chapter list links to each site, the chapter-level
   Excel downloads resolve with distinct site and date filenames, and each
   chapter can switch sites from the left of its header. Verify the capacity
   overview and growth ranking against SAM, and check the shared chart layout,
   legends and tooltips.
   Deliver `outputs/<run-id>/index.html` as the main entry and the sibling
   `outputs/<run-id>.zip` for offline sharing. The ZIP opens at `index.html`
   after extraction.

Use the narrower PA or SAM skills for standalone parsing, technical changes, or
single-engine reports.
