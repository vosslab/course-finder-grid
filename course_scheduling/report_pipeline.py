"""
End-to-end orchestration for one schedule report run.

Loads the durable full-section memory, detects per-subject changes, builds the
email text, generates the merged workbook in-process, sends the email (unless
dry-run), and persists the cache and memory. A single-shot command runs this
pipeline in-process; recurring loop fires start that command in a short-lived
subprocess before it runs the pipeline.
"""

# Standard Library
import os
import shutil
import logging
import datetime
import tempfile

# local repo modules
import course_scheduling.csv_cache
import course_scheduling.email_report
import course_scheduling.email_sender
import course_scheduling.change_detect
import course_scheduling.change_summary
import course_scheduling.report_logging
import course_scheduling.workbook_builder
import course_scheduling.full_course_memory
import course_scheduling.term_code

# The package holds code only; runtime state (logs, generated grids) lives at
# the repo root so course_scheduling/ stays code-only.
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(PACKAGE_DIR)


#============================================

def refresh_baseline(term_code: str, subjects: list, *, report_name: str | None = None,
		crns: frozenset[str] | None = None) -> None:
	"""
	Fetch and persist a baseline without composing or sending an email.

	Args:
		term_code: Banner term code.
		subjects: Subject codes to fetch and cache.
		report_name: Optional report name selecting isolated cache state.
		crns: Optional CRNs selecting sections for this report.
	"""
	course_scheduling.report_logging.setup_logging()
	logging.info("=== Course Schedule Baseline Refresh ===")
	cache_dir = None
	if report_name is not None:
		cache_dir = course_scheduling.csv_cache.report_cache_dir(report_name)
	memory_path = course_scheduling.csv_cache.full_memory_path(cache_dir)
	memory = course_scheduling.full_course_memory.load_memory(
		memory_path
	)
	tmp_dir = tempfile.mkdtemp(prefix="course_schedule_")
	try:
		check_result = course_scheduling.change_detect.check_for_changes(
			term_code, subjects, tmp_dir, memory, False, cache_dir=cache_dir,
			crns=crns, seed_missing=report_name is not None,
		)
		changed_subjects, change_details, _all_changed, unavailable_subjects = check_result
		available_subjects = [
			subject for subject in subjects
			if subject not in unavailable_subjects
		]
		course_scheduling.csv_cache.update_csv_cache(
			term_code, tmp_dir, available_subjects, cache_dir
		)
		fired_events = []
		for subject in changed_subjects:
			fired_events.extend(change_details[subject]["full_events"])
		course_scheduling.full_course_memory.record_full_events(memory, term_code, fired_events)
		course_scheduling.full_course_memory.save_memory(
			memory_path, memory
		)
		logging.info("baseline refreshed: %d subjects cached", len(subjects))
	finally:
		shutil.rmtree(tmp_dir, ignore_errors=True)


#============================================

def run_report(term_code: str, subjects: list, dry_run: bool, *,
		report_name: str | None = None,
		recipients: tuple[str, ...] = course_scheduling.email_sender.RECIPIENTS,
		crns: frozenset[str] | None = None) -> None:
	"""
	Run one schedule report end-to-end for a term and subject set.

	Args:
		term_code: Banner term code.
		subjects: Subject codes to check and grid across.
		dry_run: When True, detect changes and compose the email but neither
			generate the workbook nor send the email; memory stays untouched.
		report_name: Optional report name selecting isolated state and attachment.
		recipients: Approved recipients for this report.
		crns: Optional CRNs selecting sections for this report.
	"""
	course_scheduling.report_logging.setup_logging()
	logging.info("=== Course Schedule Report ===")
	logging.info("Report: %s, Term code: %s, Dry run: %s", report_name, term_code, dry_run)
	cache_dir = None
	if report_name is not None:
		cache_dir = course_scheduling.csv_cache.report_cache_dir(report_name)
	memory_path = course_scheduling.csv_cache.full_memory_path(cache_dir)

	# Load durable full-section memory before parsing so first-run seeding and
	# snapshot-vs-memory detection both see the prior state.
	memory = course_scheduling.full_course_memory.load_memory(memory_path)

	# Create a temporary directory for downloads and parsed CSVs.
	tmp_dir = tempfile.mkdtemp(prefix="course_schedule_")

	try:
		check_result = course_scheduling.change_detect.check_for_changes(
			term_code, subjects, tmp_dir, memory, True, cache_dir=cache_dir,
			crns=crns, seed_missing=report_name is not None,
		)
		changed_subjects, change_details, all_changed_subjects, unavailable_subjects = check_result

		# Server outages stay in the log but do not make a report email-worthy.
		# If another subject changed, the email below still discloses the outage.
		if not changed_subjects:
			if all_changed_subjects and not dry_run:
				course_scheduling.csv_cache.update_csv_cache(
					term_code, tmp_dir, all_changed_subjects, cache_dir
				)
			# Persist first-run seeding and the term key even with no email to send.
			# A dry run leaves the memory file untouched.
			if not dry_run and len(unavailable_subjects) < len(subjects):
				course_scheduling.full_course_memory.save_memory(memory_path, memory)
			logging.info("No meaningful course changes detected; no email sent.")
			return

		logging.info("Changed subjects: %s", ", ".join(changed_subjects))
		change_summary_text = course_scheduling.change_summary.build_change_summary(
			changed_subjects, change_details
		)
		available_subjects = [
			subject for subject in subjects
			if subject not in unavailable_subjects
		]

		# Build email subject and body from today's date and the last run.
		today = datetime.date.today()
		term_label = course_scheduling.term_code.term_code_to_label(term_code)
		email_subject = course_scheduling.email_report.build_email_subject(
			today, term_label if report_name is not None else None, report_name
		)
		last_run = course_scheduling.csv_cache.get_last_run_date(
			term_code, available_subjects, cache_dir
		)
		email_body = course_scheduling.email_report.build_email_body(
			today,
			last_run,
			changed_subjects,
			len(subjects),
			change_summary_text,
			unavailable_subjects,
		)

		if dry_run:
			logging.info("Email subject: %s", email_subject)
			logging.info("Email body:\n%s", email_body)
			logging.info("Dry run: skipping report generation and email.")
			return

		# Generate the xlsx report in-process via the workbook coordinator.
		# Generated grids land in the repo-root output/ dir, not in the package.
		output_dir = os.path.join(REPO_ROOT, "output")
		html_files = [
			os.path.join(tmp_dir, f"course_finder_{term_code}_{subject}.html")
			for subject in available_subjects
		]
		if report_name is None:
			grid_configs = course_scheduling.workbook_builder.default_grid_configs(
				term_code, available_subjects, output_dir, crns
			)
			xlsx_path = course_scheduling.workbook_builder.build_term_workbook_from_html_files(
				term_code, html_files, grid_configs, output_dir
			)
		else:
			xlsx_path = course_scheduling.workbook_builder.build_report_workbook_from_html_files(
				report_name, term_code, html_files, available_subjects, output_dir, crns
			)
		email_body += f"\nAttached: {os.path.basename(xlsx_path)}\n"

		# Send email first; if this raises, cache stays untouched.
		course_scheduling.email_sender.send_email(
			recipients, email_subject, email_body, xlsx_path
		)

		# Update cache ONLY after email sends successfully.
		course_scheduling.csv_cache.update_csv_cache(
			term_code, tmp_dir, all_changed_subjects, cache_dir
		)

		# Record fired full events and persist memory beside the cache update so the
		# same sections stay silent next run unless their capacity increases.
		fired_events = []
		for subject in changed_subjects:
			fired_events.extend(change_details[subject]["full_events"])
		course_scheduling.full_course_memory.record_full_events(memory, term_code, fired_events)
		course_scheduling.full_course_memory.save_memory(memory_path, memory)
		logging.info("Done.")
	finally:
		shutil.rmtree(tmp_dir, ignore_errors=True)
