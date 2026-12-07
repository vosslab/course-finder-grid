# Plan: Semester schedule comparison

## Goal and context

Build one Excel list that compares a target semester with earlier offerings of the same semester.
Faculty can identify missing courses or sections and changed meeting schedules without switching
between term workbooks. Reuse Course Finder downloads and the raw parser. An earlier live probe
returned 118, 140, and 139 sections across the requested four subjects; those observations are
feasibility evidence, not expected counts for future runs.

## Design philosophy

Keep it simple: align raw sections before cross-list resolution or grid generation, then write
one readable list with optional detail columns using the existing workbook tools.

## Scope

- Add `launchers/build_semester_comparison.py -t 202810`. Compare the same semester two years
  and one year earlier (`202610`, `202710`), in chronological order. A comma-separated list
  passed to `-s` replaces the default `BIOL`, `PHYS`, `CHEM`, `BCHM` subjects.
  Use `-o` to select an `.xlsx` path. The default is
  `output/Fall_2027_schedule_comparison-YYYY_MM_DD.xlsx` for target `202810`.
- Use the existing sessioned Course Finder GET/POST and raw parser. Validate exact requested
  term and subject and section identities. Accept a verified explicit empty result. Preserve
  an existing workbook on download, validation, or save failure; publish the final file atomically.
- Identify each section by full term plus normalized subject/course/section label, preserving
  course suffixes and literal section codes such as `24B` and `01`. Align labels across all
  terms before cross-list merging or grid filtering.
- Write one `List` sheet. Visible columns include Course, Title, Availability, Schedule change,
  and each term's meeting ranges. Above the table, show source terms and UTC retrieval stamps.
  Put all detail columns in one collapsed group: subject, full course number, section, target
  course section count, latest prior offering's term code and label, first start as a native
  Excel time, and each term's reported campus, raw enrollment/capacity, instructor, and When/Where.
- Count target sections across all downloaded target rows for the full subject/course identity.
  An absent target section is `Missing course` when that count is zero, otherwise `Missing section`.
  Target-only labels are `Added`; a label that skips the latest comparison and reappears in the
  target is `Returning`; other target labels are `Continuing`.
- Compare complete meeting blocks by day, start, and end, independent of room and block order.
  Keep Saturday and Sunday distinct through an opt-in parser mode that preserves existing parser
  defaults. Represent Online/TBA and absence explicitly, with informative change labels.
- Color individual status cells with black text: Missing course uses Extra light Red `#FFCCCC`
  (14.76:1); Missing section uses Extra light Dark yellow `#FFFFCC` (20.43:1); a schedule change
  uses Extra light Light orange `#FFECCC` (18.12:1). `Not applicable`, `Unchanged`, and
  `Review required` remain plain. Record assignments in the repository palette reference.

## File scope

Expected edits and generated material follow these boundaries.

| File or directory | Intended change | Canonical source, for generated output |
| --- | --- | --- |
| `launchers/build_semester_comparison.py` | Launch the comparison command | Approved source/CLI contract |
| `course_scheduling/comparison_cli.py` | Validate arguments and download raw results | Approved source/CLI contract |
| `course_scheduling/semester_comparison.py` | Alignment and comparison | Raw Course Finder sections |
| `course_scheduling/html_tokens.py` | Opt-in distinct weekend handling | Existing parser behavior |
| `course_scheduling/comparison_writer.py` | One-list workbook and atomic save | Comparison model |
| `tests/test_semester_comparison.py` | Offline source and comparison checks | Approved model contracts |
| `tests/test_comparison_writer.py` | Workbook roundtrip and failure checks | Approved workbook contract |
| `tests/test_semester_comparison_cli.py` | Command integration and argument checks | Approved CLI contract |
| `docs/USAGE.md` | Routine comparison use and workbook reading | Command and workbook behavior |
| `README.md`, `docs/CODE_ARCHITECTURE.md`, `docs/FILE_STRUCTURE.md`, `docs/FILE_FORMATS.md` | Document the comparison workflow and output | Command and workbook behavior |
| `docs/REPO_COLOR_PALETTE.md` | Comparison status assignments | `docs/COLOR_PALETTE.md` |
| `docs/CHANGELOG.md` | One entry covering plan and delivered work | Accepted change |
| `docs/active_plans/workstreams/semester_comparison_execution.md` | Ownership and acceptance evidence | Manager decisions |
| `output/*.xlsx` | Generated comparison workbook | Downloaded source and comparison command |

## Milestones

Each milestone has a single owner; the manager accepts the result against the approved contract.

| M | Title | Summary | Goal |
| --- | --- | --- | --- |
| 1 | Validated source | Source/CLI owner reuses raw downloads and validates provenance and identities. | Trustworthy sections, including verified empty results |
| 2 | Section alignment | Comparison owner aligns complete labels across chronological terms. | Preserve suffixes and literal sections without cross-list merging |
| 3 | Comparison model | Comparison owner computes availability, counts, prior offerings, and meeting changes. | Correct missing, added, returning, and continuing cases |
| 4 | List workbook | Workbook owner writes visible summaries, one details group, and status-cell fills. | Readable workbook with native times and source metadata |
| 5 | Command and docs | Source/CLI owner completes arguments and atomic output; docs owner records use and colors. | Reproducible command with safe failure behavior |
| 6 | Verification and review | Fresh agents review specification, then quality, then integration; manager accepts. | Offline fixtures, synthetic full run, workbook roundtrip, and full pytest pass |

No human acceptance step is required. Verification includes failed download/validation/save behavior,
weekends, multiple blocks, absent and Online/TBA schedules, suffix identities, full target counts,
and workbook structure. Review findings remain owned tasks until corrected and checked.

*Plan created with `vosslab-skills:medium-plan-drafter`.*
