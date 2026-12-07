# Changelog

## 2026-12-07

### Additions and New Features

- Added the semester comparison command and its approved plan, offline checks, and execution
  ledger. The Excel list aligns full section labels across terms, reports missing and returning
  offerings and complete meeting changes, and preserves existing output on failure. Documented
  command use, collapsed details, target section counts, and accessible status-cell colors.
- Added YAML-configured email reports with independent schedules, recipients, terms, and optional
  Banner CRN lists. The science report can track Spring and Fall 2027 in the same `cfmail` session.
- Added per-report baselines and labeled workbook attachments so reports with overlapping courses
  can track their own changes and deliver the right workbook.

### Behavior or Interface Changes

- Reorganized semester comparisons into Summary, Previously Offered, subject, and Source Data
  tabs. The summary counts courses and sections separately and dates observed changes in
  delivery, campus, and section codes. The historical tab shows prior counts and enrollment.
  Section tabs use neutral availability labels and retain exact section codes and status colors.
- Split the comparison's combined course column into filterable identifiers. Full course numbers,
  section codes, and titles appear separately, with subject filters in the cross-subject tables.
- Report campus additions and absences on separate comparison rows and compare formats within
  each campus. Campus availability uses confirmed location evidence from Course Finder.
- Moved the change history to Offering Changes and kept Summary as a counts table. Both
  sheets start with column headers for CSV export. Updated the documentation and preview.
- Clarified the Summary counts by naming the prior term and distinguishing absent section
  codes from courses with zero draft sections. Updated the usage guide and preview.
- Approved two additional faculty recipients for schedule reports. Configured separate health
  sciences and biology plus health sciences workbooks for Spring and Fall 2027, with each workbook
  routed to its assigned recipient.
- Omitted empty tabs from schedule workbooks, including lab tabs with no matching sections.
  Workbooks with zero matching courses contain a single `No courses` tab.

### Fixes and Maintenance

- Pruned overlapping semester comparison, email alert, logging, and title-formatting tests.
  Removed narrow checks for malformed inputs and temporary-file cleanup. The live grid smoke
  test runs directly, so its single-test batch wrapper was removed from the test directory.
- Updated comparison documentation and refreshed the README preview with the Summary sheet.
- Refreshed the README, installation, usage, architecture, file map, formats, development,
  troubleshooting, and related-projects docs. Updated the unreleased 26.12 news and release
  notes. Replaced the old grid PNG with a current WebP and added an illustrative comparison
  workbook preview, both rendered through LibreOffice.
- Routed semester comparison through its launcher, fixed the history to the previous two
  matching semesters, and added comma-separated subject selection with `-s`. Updated the
  workflow and workbook references and made the workbook tests check logical columns.
- Recognized Banner labels with letter-suffixed course numbers and alphabetic section codes,
  such as `ALH 342A-NMH`. Timed sections retain those labels in the grid.
- Wrapped 23 course-scheduling source lines to meet the 120-character line limit.
- Made the report configuration's safe YAML loader explicit and adjusted test fixtures to pass
  the source indentation check.
- Placed the CSV and email entry points and email supervisor in `launchers/`. The package owns
  CSV argument parsing and workbook generation.
- Synchronized shared style guides, tests, and repository support files from the starter template.

### Developer Tests and Notes

- Verified the new report routing, the subject lists in all four workbooks, and the rebuilt Mail
  helper's startup test. Spring ALH sections with TBA meeting times appear in the raw-data sheet.
- Verified the YAML cutover on the mailer host. Spring snapshots were copied with their original
  timestamps, Fall snapshots were seeded from Banner, and the Mail startup check passed.
- Planned YAML configuration for the [course email scheduler](active_plans/active/dual_term_email_scheduler.md),
  starting with Spring and Fall 2027 and covering future instructor reports with their own check
  schedules, sections, and recipients. The cutover preserves pending Spring alerts.
- Moved older changelog entries to [CHANGELOG-2026-09a.md](CHANGELOG-2026-09a.md) after the
  active changelog passed 800 lines.

## 2026-09-25

### Behavior or Interface Changes

- Updated the email daemon to report Spring 2027 (`202720`).

### Fixes and Maintenance

- Synchronized shared style guides, tests, and repository support files from the starter template.
