"""Email schedule report: one-shot or recurring --loop mode."""

# Standard Library
import os
import sys
import shutil
import logging
import argparse
import datetime
import tempfile
import subprocess

# local repo modules
import course_scheduling.report_logging
import course_scheduling.report_scheduler

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_SCRIPT = os.path.join(REPO_ROOT, 'launchers', 'email_schedule_report.py')

# Default science subject set; the library is subject-agnostic.
# Override with --subject to run another department's subject set.
DEFAULT_SUBJECTS = ["BIOL", "PHYS", "CHEM", "BCHM"]


#============================================

def build_child_command(term_code: str, subjects: list) -> list:
	"""
	Build the one-shot scheduled-report command for a term and subject set.

	Args:
		term_code: Banner term code.
		subjects: Subject codes to check and grid across.

	Returns:
		Argument vector for a sending one-shot child process.
	"""
	command = [sys.executable, REPORT_SCRIPT, '-t', term_code]
	for subject in subjects:
		command.extend(['--subject', subject])
	command.append('-e')
	return command


#============================================

def parse_args() -> argparse.Namespace:
	"""
	Parse command-line arguments.

	Returns:
		Arguments with term, subjects, dry-run, loop, and baseline-refresh state.
	"""
	parser = argparse.ArgumentParser(
		description="Download course HTML, detect changes, and email schedule grid xlsx."
	)
	parser.add_argument(
		'-t', '--term', dest='term_code',
		help='Banner term code, for example 202710',
	)
	parser.add_argument('--config', help='Local YAML file defining named reports')
	parser.add_argument('--report', help='Named report for a single configured term check')
	parser.add_argument(
		'--subject', dest='subjects', action='append', metavar='SUBJ',
		help='Subject code (repeatable; default: BIOL PHYS CHEM BCHM)',
	)
	parser.add_argument(
		'-e', '--send-email', dest='dry_run', action='store_false',
		help='Send the email (default is dry-run mode)',
	)
	parser.add_argument(
		'-n', '--dry-run', dest='dry_run', action='store_true',
		help='Only detect changes; do not send email',
	)
	parser.set_defaults(dry_run=True)
	mode_group = parser.add_mutually_exclusive_group()
	mode_group.add_argument(
		'--loop', action='store_true',
		help='Run on the configured or default weekly schedule',
	)
	mode_group.add_argument(
		'--refresh-baseline', '--prime', dest='refresh_baseline',
		action='store_true',
		help='Fetch and save a baseline without composing or sending email',
	)
	mode_group.add_argument(
		'--check-config', action='store_true', help='Validate the report YAML and exit',
	)
	args = parser.parse_args()
	if args.config is None:
		if args.report or args.check_config:
			parser.error('--report and --check-config require --config')
		if args.term_code is None:
			parser.error('--term is required without --config')
		if not args.subjects:
			args.subjects = list(DEFAULT_SUBJECTS)
	elif args.subjects is not None:
		parser.error('--subject cannot override a configured report')
	elif args.loop or args.check_config:
		if args.term_code is not None or args.report is not None:
			parser.error('--loop and --check-config use all reports in the configuration')
	elif args.term_code is None or args.report is None:
		parser.error('a configured one-shot or refresh requires --report and --term')
	return args


#============================================

def process_mode(args: argparse.Namespace) -> str:
	"""
	Return the human-readable execution mode for logging.

	Args:
		args: Parsed command-line arguments.

	Returns:
		One of loop, baseline-refresh, dry-run, or send.
	"""
	if args.loop:
		return "loop"
	if args.refresh_baseline:
		return "baseline-refresh"
	if args.dry_run:
		return "dry-run"
	return "send"


#============================================

def run_scheduled_child(command: list, term_code: str, report_name: str = "legacy") -> None:
	"""Log each sequential child and let the scheduler continue after failures."""
	logging.info("Scheduled report child starting: report=%s term=%s", report_name, term_code)
	result = subprocess.run(command, check=False)
	if result.returncode != 0:
		logging.error(
			"Scheduled report child failed: report=%s term=%s exit_code=%d; scheduler continues",
			report_name, term_code, result.returncode,
		)
	else:
		logging.info("Scheduled report child completed: report=%s term=%s", report_name, term_code)


#============================================

def run_configured_loop(config_path: str) -> None:
	"""Keep the scheduler and all its children on the same configuration until restart."""
	import course_scheduling.report_config as report_config
	with tempfile.TemporaryDirectory(prefix='course_report_config_') as tmp_dir:
		snapshot_path = os.path.join(tmp_dir, 'reports.yaml')
		shutil.copyfile(config_path, snapshot_path)
		reports = report_config.load_reports(snapshot_path)
		schedule = set().union(*(report.schedule for report in reports.values()))
		for report_name, report in reports.items():
			logging.info("Scheduled report configured: report=%s terms=%s subjects=%s",
				report_name, ','.join(report.terms), ','.join(report.subjects))

		def report_callback(target: datetime.datetime) -> None:
			"""Dispatch every report and term belonging to the nominal weekly slot."""
			slot = (target.weekday(), target.hour, target.minute)
			for report_name, report in reports.items():
				if slot in report.schedule:
					for term_code in report.terms:
						command = [sys.executable, REPORT_SCRIPT, '--config',
							snapshot_path, '--report', report_name, '-t', term_code, '-e']
						run_scheduled_child(command, term_code, report_name)

		course_scheduling.report_scheduler.run_loop(report_callback, schedule)


#============================================

def run_mode(args: argparse.Namespace) -> None:
	"""
	Run the selected report mode after logging is configured.

	Single-shot mode is a dry run unless sending or refreshing is requested.
	"""
	term_code = args.term_code
	subjects = args.subjects
	if args.loop:
		if args.config is not None:
			run_configured_loop(args.config)
		else:
			command = build_child_command(term_code, subjects)

			def legacy_callback(_target: datetime.datetime) -> None:
				"""Run one legacy report at each slot on the default schedule."""
				run_scheduled_child(command, term_code)

			course_scheduling.report_scheduler.run_loop(legacy_callback)
		return

	import course_scheduling.report_pipeline as report_pipeline
	options = {}
	if args.config is not None:
		import course_scheduling.report_config as report_config
		report = report_config.load_reports(args.config).get(args.report)
		if report is None or term_code not in report.terms:
			raise ValueError(f"Term {term_code!r} is not configured for report {args.report!r}.")
		subjects = list(report.subjects)
		options = {'report_name': args.report, 'crns': report.sections.get(term_code)}
		if not args.refresh_baseline:
			options['recipients'] = report.recipients
	if args.refresh_baseline:
		report_pipeline.refresh_baseline(term_code, subjects, **options)
		return
	report_pipeline.run_report(term_code, subjects, args.dry_run, **options)


#============================================

def main() -> None:
	"""
	Configure logging and run one report-process mode.
	"""
	args = parse_args()
	if args.check_config:
		import course_scheduling.report_config as report_config
		try:
			report_config.load_reports(args.config)
		except (ValueError, OSError) as error:
			raise SystemExit(f"Invalid report configuration: {error}") from None
		return
	course_scheduling.report_logging.setup_logging()
	mode = process_mode(args)
	logging.info(
		"Email schedule process starting: mode=%s report=%s term=%s subjects=%s",
		mode,
		args.report,
		args.term_code,
		",".join(args.subjects or []),
	)
	try:
		run_mode(args)
	except Exception:
		course_scheduling.report_logging.log_process_failure(
			mode, args.term_code, args.subjects or []
		)
		raise


if __name__ == '__main__':
	main()
