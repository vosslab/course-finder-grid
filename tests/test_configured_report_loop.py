"""The YAML launcher dispatches due report terms in order through one scheduler."""

# Standard Library
import pathlib
import datetime
import subprocess
import collections.abc

# PIP3 modules
import yaml
import pytest

# local repo modules
import course_scheduling.report_cli
import course_scheduling.email_sender
import course_scheduling.report_scheduler


#============================================

def test_configured_loop_runs_due_terms_after_a_report_failure(
		tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
	"""A report failure leaves later terms eligible, and each slot uses one config snapshot."""
	config = tmp_path / 'reports.yaml'
	recipient = course_scheduling.email_sender.RECIPIENTS[0]
	config.write_text(yaml.safe_dump({'reports': {
		'science': {'terms': ['202720', '202810'], 'subjects': ['BIOL'],
			'recipients': [recipient], 'schedule': [{'days': ['mon', 'tue'], 'at': '08:03'}]},
		'math': {'terms': ['202810'], 'subjects': ['MATH'],
			'recipients': [recipient], 'schedule': [{'days': ['mon'], 'at': '08:03'}]},
	}}, sort_keys=False), encoding='utf-8')
	original = config.read_text(encoding='utf-8')
	calls = []

	def run_child(command: list[str], *, check: bool) -> subprocess.CompletedProcess:
		"""Record the report and term while responding like an isolated report child."""
		snapshot = pathlib.Path(command[command.index('--config') + 1])
		assert snapshot.read_text(encoding='utf-8') == original
		calls.append((command[command.index('--report') + 1], command[command.index('-t') + 1]))
		return subprocess.CompletedProcess(command, 1 if len(calls) == 1 else 0)

	def run_slots(callback: collections.abc.Callable[[datetime.datetime], None],
			schedule: set[tuple[int, int, int]]) -> None:
		"""Deliver two nominal times without sleeping or running a real child."""
		assert schedule == {(0, 8, 3), (1, 8, 3)}
		config.write_text('edited while the scheduler is running', encoding='utf-8')
		callback(datetime.datetime(2027, 1, 4, 8, 3))
		callback(datetime.datetime(2027, 1, 5, 8, 3))

	monkeypatch.setattr(course_scheduling.report_cli.subprocess, 'run', run_child)
	monkeypatch.setattr(course_scheduling.report_scheduler, 'run_loop', run_slots)
	course_scheduling.report_cli.run_configured_loop(str(config))
	assert calls == [('science', '202720'), ('science', '202810'), ('math', '202810'),
		('science', '202720'), ('science', '202810')]
