"""
Tests for persistent email-report failure logging.

These tests write only under tmp_path and exercise traceback persistence and
size-based rotation without running the daemon or any network code.
"""

# Standard Library
import os
import logging

# PIP3 modules
import pytest

# local repo modules
import course_scheduling.report_logging


#============================================
# helpers

def owned_handlers() -> list:
	"""
	Return report handlers currently attached to the root logger.

	Returns:
		List of handlers owned by report_logging.
	"""
	handler_names = {
		course_scheduling.report_logging.FILE_HANDLER_NAME,
		course_scheduling.report_logging.STREAM_HANDLER_NAME,
	}
	logger = logging.getLogger()
	handlers = [
		handler for handler in logger.handlers
		if handler.get_name() in handler_names
	]
	return handlers


def close_owned_handlers() -> None:
	"""Remove and close report handlers so tests do not leak global logging state."""
	logger = logging.getLogger()
	for handler in owned_handlers():
		logger.removeHandler(handler)
		handler.close()


def configure_temp_log(monkeypatch: pytest.MonkeyPatch, tmp_path: str) -> str:
	"""
	Point report logging at a temporary file.

	Args:
		monkeypatch: Pytest monkeypatch helper.
		tmp_path: Temporary test directory.

	Returns:
		Path to the temporary report log.
	"""
	close_owned_handlers()
	log_dir = os.path.join(tmp_path, "logs")
	log_file = os.path.join(log_dir, "email_schedule_report.log")
	monkeypatch.setattr(course_scheduling.report_logging, "LOG_DIR", log_dir)
	monkeypatch.setattr(course_scheduling.report_logging, "LOG_FILE", log_file)
	return log_file


#============================================
# persistent failures and rotation

def test_process_failure_persists_context_and_traceback(
		monkeypatch: pytest.MonkeyPatch, tmp_path: str) -> None:
	"""An active exception is written with process context and its traceback."""
	log_file = configure_temp_log(monkeypatch, tmp_path)
	course_scheduling.report_logging.setup_logging()

	try:
		raise ValueError("simulated report failure")
	except ValueError:
		course_scheduling.report_logging.log_process_failure(
			"baseline-refresh", "202710", ["BIOL", "BCHM"]
		)

	close_owned_handlers()
	with open(log_file, encoding="utf-8") as handle:
		log_text = handle.read()

	assert "mode=baseline-refresh term=202710 subjects=BIOL,BCHM" in log_text
	assert "ValueError: simulated report failure" in log_text


def test_supervisor_log_rotates_by_size(
		monkeypatch: pytest.MonkeyPatch, tmp_path: str) -> None:
	"""Supervisor restarts use the shared log and rotate it at the size limit."""
	monkeypatch.setattr(course_scheduling.report_logging, "LOG_MAX_BYTES", 200)
	log_file = configure_temp_log(monkeypatch, tmp_path)

	log_event = course_scheduling.report_logging.log_supervisor_event
	log_event("First scheduler restart " + "x" * 100)
	log_event("Second scheduler restart " + "y" * 100)
	close_owned_handlers()

	with open(f"{log_file}.1", encoding="utf-8") as handle:
		assert "First scheduler restart" in handle.read()
	with open(log_file, encoding="utf-8") as handle:
		assert "Second scheduler restart" in handle.read()
