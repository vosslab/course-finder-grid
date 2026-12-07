# Code architecture

Overview of the system design, major components, data flow, and extension points
for the `course_scheduling` package and its entry-point scripts.

## Overview

The repo generates color-coded weekly schedule grids as Excel workbooks from two
source types: live Banner Course Finder HTML pages and draft-schedule CSV exports.
A semester comparison workbook aligns Course Finder sections across three years.
A separate email path detects enrollment changes between runs and sends reports via
Mail.app. It supports both a legacy single report and named reports from a local YAML
configuration.

The `course_scheduling/` directory is a pure-code Python package. All runtime
state (cache snapshots, logs, generated workbooks) lives at the repo root in
`cache/`, `logs/`, and `output/`, which are gitignored.

## Major components

### Entry-point scripts

| Script | Purpose |
| --- | --- |
| [build_grids_from_html.py](../build_grids_from_html.py) | Root launcher: download HTML, build preset grid matrix, write merged workbook to `output/` |
| [test_email_permission.py](../test_email_permission.py) | Send the CourseFinderMailer permission and delivery test |
| [build_course_finder_mailer.sh](../build_course_finder_mailer.sh) | Build and locally sign the native Mail.app helper |
| [launchers/build_grid_from_csv.py](../launchers/build_grid_from_csv.py) | One-off grid from a CSV export; accepts full filter set |
| [launchers/build_semester_comparison.py](../launchers/build_semester_comparison.py) | Compare the target semester with the same semester in the previous two years |
| [launchers/email_schedule_report.py](../launchers/email_schedule_report.py) | One-shot or looping change-detection report; sends email via Mail.app |
| [run_email_tmux.sh](../run_email_tmux.sh) | Starts the email daemon in a named tmux session |

### Command and argument layer

- [course_scheduling/cs_cli.py](../course_scheduling/cs_cli.py): CSV grid command and shared
  course-filter flags.
- [course_scheduling/comparison_cli.py](../course_scheduling/comparison_cli.py): validates
  comparison arguments, loads Course Finder raw rows for three terms, and runs the workbook writer.
- [course_scheduling/report_cli.py](../course_scheduling/report_cli.py): validates report modes,
  snapshots configured YAML for a loop, and starts one-shot report children.
- [course_scheduling/report_config.py](../course_scheduling/report_config.py): safely loads and
  validates named-report terms, subjects, recipients, optional CRNs, and weekly schedules.
- [course_scheduling/course_filter.py](../course_scheduling/course_filter.py): `FilterSpec` dataclass
  (subjects, campus, levels, number series, lab_only) and `evaluate_class_inclusion` predicate.

### Download and parse (HTML path)

- [course_scheduling/banner_http.py](../course_scheduling/banner_http.py): opens a requests session,
  fetches the Banner Course Finder search page for a term, POSTs the FIND COURSES form per subject,
  retries transient network/server failures with a fresh session and bounded backoff, and saves HTML
  to the caller's path. Workbook builds use temporary files under `output/`; reports use a private
  temporary directory. Both workflows delete the HTML after parsing.
- [course_scheduling/banner_parser.py](../course_scheduling/banner_parser.py): reads a saved HTML file
  with `lxml`, iterates `courseResultsBox` divs, and produces filtered course dicts plus raw and
  lab-debug audit rows.
- [course_scheduling/html_tokens.py](../course_scheduling/html_tokens.py): low-level primitives for
  day/time token normalization, `dataLabel`/`dataValue` lookup, meeting-block parsing, and campus
  inference.
- [course_scheduling/html_courses.py](../course_scheduling/html_courses.py): applies `FilterSpec` and
  expands parsed course dicts into per-meeting grid rows; delegates parsing to `banner_parser`.
- [course_scheduling/crosslist_resolver.py](../course_scheduling/crosslist_resolver.py): union-find
  merging of cross-listed sections into slash-delimited labels.
- [course_scheduling/enrollment_parse.py](../course_scheduling/enrollment_parse.py): parses Banner
  "Enrolled / capacity" text into a fill ratio.

### CSV path

- [course_scheduling/csv_courses.py](../course_scheduling/csv_courses.py): reads a draft-schedule CSV
  with `csv.DictReader`, applies `FilterSpec`, and produces per-meeting grid rows.

### Grid model and rendering

- [course_scheduling/grid_model.py](../course_scheduling/grid_model.py): pure in-memory grid; builds a
  day/time-slot structure from 07:00 to 23:45 in 15-minute steps (68 slots); holds no openpyxl logic.
- [course_scheduling/xlsx_writer.py](../course_scheduling/xlsx_writer.py): consumes the grid model and
  writes the spreadsheet with openpyxl; merges duration cells, writes day/time labels, colors by
  course identity, and shades the common hour.
- [course_scheduling/schedule_colors.py](../course_scheduling/schedule_colors.py): deterministic pastel
  fill colors keyed on subject hue, course level (lightness), and enrollment/waitlist state.
- [course_scheduling/schedule_time.py](../course_scheduling/schedule_time.py): time-slot arithmetic
  helpers.

### Workbook coordinator

- [course_scheduling/workbook_builder.py](../course_scheduling/workbook_builder.py): thin coordinator;
  owns the preset matrix of `GridConfig` objects (lower undergrad, full undergrad, 300-level, graduate,
  Schaumburg, lab-only, raw table, all-courses); sequences download -> parse -> filter -> grid ->
  write -> merge for one term.
- [course_scheduling/xlsx_merge.py](../course_scheduling/xlsx_merge.py): copies multiple single-sheet
  xlsx files into one multi-tab workbook, preserving formatting and merged cells.

### Analysis and audit tables

- [course_scheduling/parser_audit_tables.py](../course_scheduling/parser_audit_tables.py): CSV and xlsx
  writers for the raw parsed table and lab-filter debug rows; supports auditing of the parse/filter stage.
- [course_scheduling/schedule_analysis_tables.py](../course_scheduling/schedule_analysis_tables.py): xlsx
  writers for two policy-audit tables (common-hour overlaps and off-block starts).

### Semester comparison

- [course_scheduling/semester_comparison.py](../course_scheduling/semester_comparison.py): aligns
  raw rows by section label before cross-list merging and compares availability and meeting blocks.
  It also compares observed course offerings across years for format and section-code changes,
  tracking availability independently at each campus.
- [course_scheduling/comparison_writer.py](../course_scheduling/comparison_writer.py): writes
  separate tables for totals, offering changes, historical courses, and subject sections, plus source data.
  It atomically saves the finished workbook.

### Change detection and email path

- [course_scheduling/change_detect.py](../course_scheduling/change_detect.py): pure
  `evaluate_subject_changes` seam (used by both production and unit tests); also owns
  `check_for_changes`, which downloads and parses each subject then diffs against the cache.
  Report mode records individual HTTP 5xx subjects as unavailable; baseline refresh mode
  remains fail-closed.
- [course_scheduling/csv_diff.py](../course_scheduling/csv_diff.py): CSV row loading and row-level
  comparison helpers.
- [course_scheduling/csv_cache.py](../course_scheduling/csv_cache.py): on-disk cache under `cache/`;
  per-subject CSV snapshots and durable full-section memory, isolated under `cache/reports/<name>/`
  for named reports.
- [course_scheduling/full_course_memory.py](../course_scheduling/full_course_memory.py): YAML-backed
  per-term memory of which CRNs have been reported full; prevents duplicate "now full" emails when
  capacity stays the same.
- [course_scheduling/change_summary.py](../course_scheduling/change_summary.py): human-readable text
  builders for reportable field and schedule changes plus full-section events.
- [course_scheduling/email_report.py](../course_scheduling/email_report.py): composes subject line and
  body for the change report; no transport logic.
- [course_scheduling/email_sender.py](../course_scheduling/email_sender.py): writes a private,
  bounded request and launches `CourseFinderMailer.app`; accepts only the checked-in recipient
  allowlist. [course_scheduling/report_config.py](../course_scheduling/report_config.py) checks
  configured recipients against that allowlist before a report runs.
- The root-level
  [course_finder_mailer/course_finder_mailer.swift](../course_finder_mailer/course_finder_mailer.swift)
  is the native Automation identity. It validates the request, explicitly asks
  macOS for Mail consent when it is undecided, and invokes a static parameterized
  AppleScript handler for `Mail.app`. Already-approved scheduled sends keep the
  helper UI hidden.
- [course_scheduling/report_pipeline.py](../course_scheduling/report_pipeline.py): end-to-end
  orchestration for one report run (load memory, detect changes, compose email, generate workbook, send,
  persist cache). Only meaningful course changes trigger an email. A triggered partial report omits
  unavailable subjects from the workbook and preserves their prior cache and full-section memory;
  an outage without a course change remains log-only.
- [course_scheduling/report_scheduler.py](../course_scheduling/report_scheduler.py): sleep-loop
  scheduler; computes the next configured weekly slot, sleeps, then invokes a caller-supplied
  callback. The legacy command uses Mon-Thu 8:03am and Fri 8:03am plus 6:07pm.

### Native Mail capability

- The root [build_course_finder_mailer.sh](../build_course_finder_mailer.sh)
  builds the app bundle in `build/course_finder_mailer/`, compiles Swift with
  `xcrun swiftc`, and applies the checked-in
  [course_finder_mailer/course_finder_mailer.entitlements](../course_finder_mailer/course_finder_mailer.entitlements).
  It verifies the signature and plist, then replaces the generated
  `CourseFinderMailer.app/` bundle. It keeps the previous app as a temporary
  backup during installation and restores it if the replacement move fails.
- [course_scheduling/email_sender.py](../course_scheduling/email_sender.py) creates an owner-only
  temporary `request.json`, launches the app with `/usr/bin/open -n -W`, and waits for the sibling
  `request.json.result.json` before the temporary directory is removed.
- The versioned JSON request carries `recipients`, `subject`, `body`, and optional `attachment_path`.
  The result carries `status` (`sent` or `failed`) and, on failure, an error message. Swift may omit
  its nil `error` field on success. The helper accepts only an owner-controlled
  `course_finder_mailer_*` directory directly under the system temporary root.
- The Swift helper accepts the fixed recipient allowlist, bounded subject/body/request sizes, and an
  optional regular `.xlsx` attachment directly under repo-root `output/`. It returns only a bounded
  result status/error and does not return message content.
- Before sending, the helper calls `AEDeterminePermissionToAutomateTarget` without UI. If consent is
  undecided, it opens a short status window, requests TCC Automation permission for `Mail.app`, then
  sends through a static AppleScript handler with typed arguments.

### Shared utilities

- [course_scheduling/course_label.py](../course_scheduling/course_label.py): label normalization and
  course-number extraction.
- [course_scheduling/lab_filter.py](../course_scheduling/lab_filter.py): heuristic lab-section
  detection (section letter, LAB/LEC tokens, Attributes field, whitelist).
- [course_scheduling/term_code.py](../course_scheduling/term_code.py): Banner term code -> human label
  (e.g. `202710` -> `Fall_2026`).
- [course_scheduling/output_naming.py](../course_scheduling/output_naming.py): builds descriptive xlsx
  filenames from active filter selections.
- [course_scheduling/course_title.py](../course_scheduling/course_title.py): converts Banner title
  casing into reader-facing course titles.

## Data flow

### HTML grid path (primary)

```text
build_grids_from_html.py
  |
  +--> workbook_builder.default_grid_configs()   # define preset tab matrix
  |
  +--> workbook_builder.build_term_workbook()
         |
         +--> banner_http                        # POST Banner form, save temporary HTML
         |
         +--> for each GridConfig:
                |
                +--> banner_parser               # parse saved HTML -> course dicts
                |      |
                |      +--> html_tokens          # day/time normalization, meeting blocks
                |      +--> course_label         # normalize label, extract course number
                |      +--> lab_filter           # lab-section heuristic
                |      +--> course_filter        # FilterSpec predicate
                |      +--> enrollment_parse     # enrolled/capacity ratio
                |
                +--> crosslist_resolver          # merge cross-listed sections
                +--> html_courses               # expand to per-meeting grid rows
                +--> grid_model                 # build in-memory time-slot grid
                +--> xlsx_writer                # render grid to xlsx
                +--> parser_audit_tables        # write raw/debug tables
                +--> schedule_analysis_tables   # write policy-audit tables
         |
         +--> xlsx_merge                        # combine tabs into one workbook
  |
  output/<term>-merged-grid.xlsx
```

### CSV grid path

```text
launchers/build_grid_from_csv.py
  |
  +--> cs_cli                       # parse arguments and build a FilterSpec
  +--> csv_courses                  # read CSV, apply FilterSpec, expand rows
  +--> grid_model                   # build in-memory grid
  +--> xlsx_writer                  # render to xlsx
  |
  <output>.xlsx
```

### Semester comparison path

`launchers/build_semester_comparison.py` delegates to `comparison_cli`. The command fetches
each term and subject through Course Finder, validates the result, and takes the raw rows
from `banner_parser`. The comparison model aligns those rows across the three terms.
`comparison_writer` publishes the workbook once all terms have been processed.

### Email change-detection path

```text
run_email_tmux.sh
  |
  +--> default-server tmux session: launchers/run_email_scheduler.sh
         |
         +--> test_email_permission.py  # stable-helper permission gate + readiness status
         +--> optional legacy baseline refresh
         +--> scheduler loop               # restart on unexpected exit
         |
         +--> email_schedule_report.py --loop [--config FILE] -> report_cli
                |
                +--> report_config        # validates named reports and weekly slots
                +--> report_logging       # pure-stdlib rotating file log
                +--> report_scheduler     # dispatches due reports sequentially
                       |
                       +--> short-lived one-shot report child
                              |
                              +--> report_pipeline.run_report()
                                     |
                                     +--> csv_cache # independent snapshots per report
                                     +--> full_course_memory
                                     +--> change_detect
                                     |      |
                                     |      +--> banner_http + banner_parser
                                     |      +--> csv_diff
                                     |
                                     +--> change_summary
                                     +--> email_report
                                     +--> workbook_builder # reuse successful report downloads
                                     +--> email_sender      # private request + LaunchServices
                                     |      |
                                     |      +--> CourseFinderMailer.app
                                     |             |
                                     |             +--> parameterized AppleScript -> Mail.app
                                     +--> csv_cache         # persist snapshots
                                     +--> full_course_memory
```

## Testing and verification

- `pytest tests/` runs the full fast suite (unit + integration); E2E tests are excluded.
- [tests/test_email_sender.py](../tests/test_email_sender.py): verifies that the Python request
  boundary rejects recipients outside the fixed allowlist.
- [tests/test_markdown_links.py](../tests/test_markdown_links.py): verifies repo-local Markdown links.
- [tests/test_full_report_integration.py](../tests/test_full_report_integration.py): integration test
  covering full-section change detection and user-visible summaries with inline rows.
- [tests/test_email_report.py](../tests/test_email_report.py): user-visible partial-report wording.
- [tests/test_full_course_memory.py](../tests/test_full_course_memory.py): full-section memory logic.
- [tests/test_report_config.py](../tests/test_report_config.py): named-report YAML validation,
  including approved-recipient and weekly-slot boundaries.
- [tests/test_configured_report_loop.py](../tests/test_configured_report_loop.py): configuration
  snapshotting and configured scheduler dispatch.
- [tests/test_report_pipeline.py](../tests/test_report_pipeline.py): report pipeline state and
  send-order behavior.
- [tests/test_section_filter.py](../tests/test_section_filter.py): configured CRN selection.
- `tests/e2e/` holds non-browser E2E scripts run directly (not via pytest):
  - [tests/e2e/e2e_build_grids.py](../tests/e2e/e2e_build_grids.py): full HTML -> xlsx pipeline smoke.
- Repo-wide gates: `test_pyflakes_code_lint.py`, `test_function_typing.py`,
  `test_shebangs.py`, `test_ascii_compliance.py`, `test_markdown_links.py`,
  `test_import_requirements.py`, `test_indentation.py`.

## Extension points

- **New grid tab**: add a `GridConfig` to `workbook_builder.default_grid_configs()` with the desired
  `FilterSpec`.
- **New subject filter**: add a flag in `course_scheduling/cs_cli.py` using `add_subject_flags`.
- **New campus or level**: extend `FilterSpec` fields and `evaluate_class_inclusion` in
  `course_scheduling/course_filter.py`.
- **New color scheme**: adjust hue/lightness constants in
  `course_scheduling/schedule_colors.py`.
- **New analysis table**: add a writer module alongside
  `course_scheduling/schedule_analysis_tables.py` and call it from `workbook_builder`.
- **Named scheduled report**: add a report entry to the local
  `config/email_reports.yaml` following [YAML_FILE_FORMAT.md](YAML_FILE_FORMAT.md); choose only
  recipients in `email_sender.ALLOWED_RECIPIENTS`.
- **Non-Banner HTML source**: implement a new parser alongside `banner_parser.py` that produces the
  same course-dict schema; plug into `workbook_builder`.
- **Non-Mail.app transport**: replace `email_sender.py` with a SMTP or API module; the pipeline
  calls `email_sender.send_email()` as a single call site.

## Known gaps

- Confirm the app build, code-signing verification, and TCC consent flow on a supported macOS host with
  `Mail.app`; these OS-managed interactions are not exercised by the fast pytest suite.
