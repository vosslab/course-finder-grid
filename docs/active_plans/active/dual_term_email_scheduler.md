# Plan: Configurable course report emails

## Goal and context

Bob gets Spring 2027 (`202720`) alerts while enrollment is active and Fall 2027 (`202810`) alerts
while planning the schedule. A local YAML file sets the terms, Banner subjects, recipients, and
check times for each named report. A future MATH report can use its own schedule and cover an
entire subject or selected sections. Each checked term gets its own email and workbook when it
has reportable changes, including sections that newly fill. Routine seat counts appear in the grid.

## Design philosophy

Keep one `cfmail` session and run due reports sequentially. Use the same YAML interface for Bob's
two terms and future departments. Give each report its own baseline because the current term and
subject cache would let an earlier report consume a later report's changes.
[csv_cache.py](../../../course_scheduling/csv_cache.py)

## Scope and contracts

- Load the operator's local YAML at launch with PyYAML's safe loader. Validate report names,
  six-digit term codes, subject codes, times, and recipient lists before running any checks.
  Reject unknown fields and duplicate keys and pass child arguments as individual values.
  Keep existing one-shot commands available (ASVS 1.2.5, 1.5.2, 2.1.1, 2.2.1, 2.2.2).
- Check at configured weekdays and 24-hour times in the mailer host's local time. Run all
  reports due in a slot, one term at a time. Log the report name and term on failure and
  continue with the rest. Keep the Mail startup and restart checks (ASVS 2.3.1, 16.5.2, 16.5.3).
- Store snapshot and full-section history by report and term. Seed new report and term pairs
  and keep existing snapshots on routine restarts. Add the report name and semester to subject
  lines and workbook names. Keep build intermediates separate and place the finished attachments
  directly in `output/` for Mail helper validation.
- Choose recipients per report from the existing exact-address allowlists. For a new recipient,
  the operator approves the address in both Python and Swift and rebuilds the helper before
  enabling that report (ASVS 8.1.1). [email_sender.py](../../../course_scheduling/email_sender.py)
  [course_finder_mailer.swift](../../../course_finder_mailer/course_finder_mailer.swift)
- For a report that selects sections, use Banner CRNs by term. Apply the same scope to change
  detection, full-section alerts, and the entire workbook, including raw and analysis sheets.

## Proposed YAML

The science entry uses the existing science cadence. The MATH entry shows a weekly check. All
addresses and CRNs here are examples. Omit `sections` to include the whole subject. Use separate
reports if two terms need different schedules.

```yaml
reports:
  science:
    terms: ["202720", "202810"]
    subjects: [BIOL, PHYS, CHEM, BCHM]
    recipients: [bob@example.edu, colleague@example.edu]
    schedule:
      - {days: [mon, tue, wed, thu, fri], at: "08:03"}
      - {days: [fri], at: "18:07"}
  math:
    terms: ["202810"]
    subjects: [MATH]
    sections:
      "202810": ["12345", "12346"]
    recipients: [math-instructor@example.edu]
    schedule:
      - {days: [mon], at: "08:03"}
```

## File scope

| File | Intended change |
| --- | --- |
| [run_email_tmux.sh](../../../run_email_tmux.sh), [run_email_scheduler.sh](../../../launchers/run_email_scheduler.sh), [email_schedule_report.py](../../../launchers/email_schedule_report.py), [report_scheduler.py](../../../course_scheduling/report_scheduler.py) | Load `--config` and dispatch the report and term pairs due in each slot. |
| [report_pipeline.py](../../../course_scheduling/report_pipeline.py), [csv_cache.py](../../../course_scheduling/csv_cache.py), [email_report.py](../../../course_scheduling/email_report.py), [workbook_builder.py](../../../course_scheduling/workbook_builder.py) | Route recipients, state, and attachments by report and label each email with its term. |
| [course_filter.py](../../../course_scheduling/course_filter.py), [banner_parser.py](../../../course_scheduling/banner_parser.py), [change_detect.py](../../../course_scheduling/change_detect.py) | Apply section selection consistently once a report needs it. |
| [email_sender.py](../../../course_scheduling/email_sender.py), [course_finder_mailer.swift](../../../course_finder_mailer/course_finder_mailer.swift) | Extend the allowlists when the operator approves a new recipient. |
| `.gitignore`, `config/email_reports.yaml` | Keep the operator's settings and live addresses local. |
| `tests/`, [USAGE.md](../../USAGE.md), [YAML_FILE_FORMAT.md](../../YAML_FILE_FORMAT.md), [CODE_ARCHITECTURE.md](../../CODE_ARCHITECTURE.md), [CHANGELOG.md](../../CHANGELOG.md) | Verify and document the local example, schedule semantics, state, and operator workflow. |

## Milestones

| M | Title | Summary | Goal |
| --- | --- | --- | --- |
| 1 | Schedule Bob's reports | The implementer adds YAML loading, per-report times, baseline storage, and named workbooks. Offline, exercise both terms, then add a second report with an overlapping subject and a different check time. Verify that both reports see their own changes, receive distinct workbooks, and continue after one child fails. | Bob's config reproduces today's cadence and checks both terms. |
| 2 | Switch over `cfmail` | The operator stops the old session between reports, copies the Spring snapshots and full-section history into the science report, and seeds Fall after Banner publishes its schedule. Start with `./run_email_tmux.sh --config config/email_reports.yaml`. If Fall is unavailable, run science with Spring until Fall can be seeded. | Both terms appear in the scheduled log once configured and Spring retains its pending changes across the restart. |
| 3 | Add the first instructor report | The implementer adds CRN selection when requested and verifies a two-section input produces a workbook and change summary containing only the selected CRN. The operator supplies terms, CRNs if needed, approved addresses, and the desired cadence. Seed the new report independently. | MATH can receive a department-wide workbook or a workbook for selected sections, independently of science. |

The science report keeps change-triggered delivery. Confirm with MATH whether a weekly check
should also send a fresh workbook in weeks with zero changes before adding that delivery option.

## Deployment status

On December 7, 2026, `cfmail` switched to the local YAML configuration. Spring's snapshots and
full-section history were carried over, Fall was seeded from live Banner data, and the Mail
startup test succeeded. An offline run verified that overlapping reports produce independent
alerts and that a workbook for selected sections contains only those CRNs. The first MATH report
awaits its terms, cadence, and approved recipients.

*Plan created with `vosslab-skills:medium-plan-drafter`.*
