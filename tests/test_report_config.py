"""Tests for validated YAML course-report configuration."""

# Standard Library
import datetime
import pathlib

# PIP3 modules
import pytest

# local repo modules
import course_scheduling.email_sender
import course_scheduling.report_config
import course_scheduling.report_scheduler


#============================================
def write_config(tmp_path: pathlib.Path, text: str) -> str:
	"""Write one temporary YAML configuration."""
	path = tmp_path / "reports.yaml"
	path.write_text(text, encoding="utf-8")
	result = str(path)
	return result


#============================================
def test_load_reports_accepts_independent_reports(tmp_path: pathlib.Path) -> None:
	"""Two reports retain their own terms, sections, and weekly slots."""
	recipients = sorted(course_scheduling.email_sender.ALLOWED_RECIPIENTS)
	path = write_config(
		tmp_path,
		'reports:\n'
		'  science:\n'
		'    terms: ["202720", "202810"]\n'
		'    subjects: [BIOL, PHYS]\n'
		f'    recipients: [{recipients[0]}]\n'
		'    schedule:\n'
		'      - {days: [mon, fri], at: "08:03"}\n'
		'  math:\n'
		'    terms: ["202810"]\n'
		'    subjects: [MATH]\n'
		f'    recipients: [{recipients[1]}]\n'
		'    sections:\n'
		'      "202810": ["12345", "12346"]\n'
		'    schedule:\n'
		'      - {days: [fri], at: "18:07"}\n',
	)
	reports = course_scheduling.report_config.load_reports(path)
	assert reports["science"].terms == ("202720", "202810")
	assert reports["math"].sections == {"202810": frozenset({"12345", "12346"})}
	assert reports["science"].schedule == frozenset({(0, 8, 3), (4, 8, 3)})


#============================================
def test_load_reports_rejects_duplicate_keys_and_recipients(tmp_path: pathlib.Path) -> None:
	"""Configuration rejects ambiguous YAML and recipient capability expansion."""
	duplicate_path = write_config(tmp_path, """reports:
  science:
    terms: [\"202720\"]
    terms: [\"202810\"]
""")
	with pytest.raises(ValueError, match="Duplicate YAML key"):
		course_scheduling.report_config.load_reports(duplicate_path)
	unapproved_path = write_config(tmp_path, """reports:
  science:
    terms: [\"202720\"]
    subjects: [BIOL]
    recipients: [outside@example.edu]
    schedule:
      - {days: [mon], at: \"08:03\"}
""")
	with pytest.raises(ValueError, match="unapproved recipient"):
		course_scheduling.report_config.load_reports(unapproved_path)


#============================================
def test_load_reports_rejects_unhashable_yaml_key(tmp_path: pathlib.Path) -> None:
	"""Malformed YAML keys fail as configuration errors before scheduling starts."""
	path = write_config(tmp_path, """reports:
  ? [science]
  : terms: [\"202720\"]
""")
	with pytest.raises(ValueError, match="Invalid YAML mapping key"):
		course_scheduling.report_config.load_reports(path)


#============================================
@pytest.mark.parametrize("text", ['reports: !!python/tuple []\n', 'reports: \x00\n'])
def test_load_reports_rejects_nonstandard_yaml(tmp_path: pathlib.Path, text: str) -> None:
	"""Reject Python-specific tags and invalid characters as configuration errors."""
	path = write_config(tmp_path, text)
	with pytest.raises(ValueError, match="Invalid YAML"):
		course_scheduling.report_config.load_reports(path)


#============================================
def test_next_run_time_uses_custom_schedule() -> None:
	"""Custom report slots work independently of the legacy default."""
	now = datetime.datetime(2026, 12, 7, 8, 3)
	next_time = course_scheduling.report_scheduler.next_run_time(now, {(0, 8, 4)})
	assert next_time == datetime.datetime(2026, 12, 7, 8, 4)
