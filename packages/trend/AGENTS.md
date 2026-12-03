# Performance Trend maintenance

- This project is the sole editing source for the new performance trend package. The installed Skill is a junction, not another editable parser.
- Read the project state and data contracts before extending behavior. Stage 1 prepares inputs; Stage 2 compares sampling statistics with per-metric gates. HTML/Excel delivery starts at Stage 3, not in the comparison engine.
- Do not change SAM, PA, capacity/Case/inventory implementations or published reports as part of Trend work.
- Keep source code and private data separate. Baselines, workbooks, customer identities, private configuration, normalized datasets, run manifests and screenshots must not be uploaded, including to private repositories.
- Future admission to the shared suite is under `packages/trend`; it requires a reviewed exact source export and separate authorization. No automatic Git commit, push, merge, visibility, CI, tag or Release.
- Preserve real zero, missing reasons, UUID identities, actual windows, declared versus unknown versions and calibration limitations. Local cloud handles do not prove stable backend identity.
- Validate changed behavior with isolated synthetic cases and private real-data smoke runs. Never write synthetic data into customer history. Do not declare later stages complete.
- Local configurations are relative to their own file. Runs refuse existing output directories; frozen baselines are read-only.
