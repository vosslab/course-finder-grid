# Semester comparison execution

The approved scope is [semester_comparison.md](../active/semester_comparison.md).
The manager accepts milestones and records review and verification evidence here.

## Workstream ownership

| Workstream | Owner | Outcome | Status |
| --- | --- | --- | --- |
| M1 and M5 source/CLI | Source/CLI agent | Validated raw source, arguments, atomic publish | Accepted |
| M2 and M3 comparison | Comparison agent | Label alignment, availability, full meeting comparison | Accepted |
| M4 workbook | Workbook agent | One list, collapsed details, status-cell palette | Accepted |
| M5 documentation | Docs agent | Approved plan, use, palette, changelog, execution ledger | Accepted |
| M6 specification review | Fresh specification reviewer | Check delivered behavior against approved scope | Accepted |
| M6 quality review | Fresh quality reviewer | Check correctness and maintainability after specification review | Accepted |
| M6 integration review | Fresh integration reviewer | Check the combined result after quality review | Accepted |

## Acceptance evidence

- Historical live probe: 118/140/139 sections for the requested four subjects. This is prior
  feasibility evidence only; tests must not assert those counts.
- Clean baseline: `source source_me.sh && pytest tests/ -q`; 1542 passed.
- Post-feature suite: the same command; 1590 passed in 2.45 seconds (manager run),
  2.71 seconds (independent quality run), and 2.59 seconds (final manager run after fixture
  correction).
- Focused tests: `source source_me.sh && python3 -m pytest
  tests/test_semester_comparison_cli.py tests/test_semester_comparison.py
  tests/test_comparison_writer.py -q`; 45 passed.
- Documentation links: `source source_me.sh && pytest tests/test_markdown_links.py -q`;
  48 passed.
- Fresh specification review passed. An independent synthetic `main()` run used reversed explicit
  arguments and verified chronological terms, all five availabilities, moved second/Sunday
  timings, exact per-cell fills, native time/filter/group behavior, and preservation of the previous
  file on failure.
- Fresh quality review passed with no defects. Fresh integration review passed after replacing the
  untracked non-ASCII fixture content with escapes; explicit checks covered all nine new untracked
  files, and the corrected CLI-focused run passed 19 tests.
- Manager live run: `source source_me.sh && python3 build_semester_comparison.py -t 202810`
  generated `output/Fall_2027_schedule_comparison-2026_12_07.xlsx` after excluding confirmed
  decorative Course Finder results-box headers. Reopening the workbook with openpyxl verified
  157 labels; term counts of 118/140/139; 5 distinct missing courses; 13 missing sections;
  32 multiline rows; a `List` sheet with collapsed `H:Y` outline; full filter and freeze settings;
  and exact status colors. Palette contrast was 14.76:1 for red, 20.43:1 for yellow, and 18.12:1
  for orange.
- Workbook structure and values were verified with openpyxl and independent fixtures. Desktop
  Excel GUI rendering was not verified. On failure, generation aborts safely and preserves the
  previous output.
