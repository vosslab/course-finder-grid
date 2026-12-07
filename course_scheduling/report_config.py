"""Validated local YAML configuration for scheduled course reports."""

# Standard Library
import re
import dataclasses

# PIP3 modules
import yaml

# local repo modules
import course_scheduling.email_sender


#============================================

DAY_NUMBERS = {
	"mon": 0,
	"tue": 1,
	"wed": 2,
	"thu": 3,
	"fri": 4,
	"sat": 5,
	"sun": 6,
}
REPORT_NAME_RE = re.compile(r"[a-z][a-z0-9_]*")
TERM_CODE_RE = re.compile(r"[0-9]{6}")
SUBJECT_RE = re.compile(r"[A-Z]{2,8}")
CRN_RE = re.compile(r"[0-9]+")
TIME_RE = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")


class ConfigLoader(yaml.SafeLoader):
	"""Safe YAML loader that rejects duplicate mapping keys."""


#============================================
def construct_mapping(loader: ConfigLoader, node: yaml.nodes.MappingNode,
		deep: bool = False) -> dict:
	"""Construct one mapping and reject duplicate keys."""
	mapping = {}
	for key_node, value_node in node.value:
		key = loader.construct_object(key_node, deep=deep)
		try:
			is_duplicate = key in mapping
		except TypeError as exc:
			raise ValueError(f"Invalid YAML mapping key: {key!r}") from exc
		if is_duplicate:
			raise ValueError(f"Duplicate YAML key: {key!r}")
		try:
			mapping[key] = loader.construct_object(value_node, deep=deep)
		except TypeError as exc:
			raise ValueError(f"Invalid YAML mapping key: {key!r}") from exc
	return mapping


ConfigLoader.add_constructor(
	yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
	construct_mapping,
)


#============================================

@dataclasses.dataclass(frozen=True)
class Report:
	"""One independently scheduled course report."""

	terms: tuple[str, ...]
	subjects: tuple[str, ...]
	recipients: tuple[str, ...]
	sections: dict[str, frozenset[str]]
	schedule: frozenset[tuple[int, int, int]]


#============================================
def require_mapping(value: object, description: str) -> dict:
	"""Return a YAML mapping or raise a clear configuration error."""
	if not isinstance(value, dict):
		raise ValueError(f"{description} must be a mapping.")
	return value


#============================================
def require_string_list(value: object, description: str, pattern: re.Pattern) -> tuple[str, ...]:
	"""Validate and return a nonempty, unique list of matching strings."""
	if not isinstance(value, list) or not value:
		raise ValueError(f"{description} must be a nonempty list.")
	if not all(isinstance(item, str) and pattern.fullmatch(item) for item in value):
		raise ValueError(f"{description} contains an invalid value.")
	if len(set(value)) != len(value):
		raise ValueError(f"{description} contains a duplicate value.")
	result = tuple(value)
	return result


#============================================
def load_schedule(value: object, report_name: str) -> frozenset[tuple[int, int, int]]:
	"""Validate weekly schedule entries for one report."""
	if not isinstance(value, list) or not value:
		raise ValueError(f"reports.{report_name}.schedule must be a nonempty list.")
	slots = set()
	for entry in value:
		entry_mapping = require_mapping(entry, f"reports.{report_name}.schedule entry")
		if set(entry_mapping) != {"days", "at"}:
			raise ValueError(f"reports.{report_name}.schedule entries require days and at.")
		days = entry_mapping["days"]
		time_text = entry_mapping["at"]
		if not isinstance(days, list) or not days:
			raise ValueError(f"reports.{report_name}.schedule days must be a nonempty list.")
		if not isinstance(time_text, str) or TIME_RE.fullmatch(time_text) is None:
			raise ValueError(f"reports.{report_name}.schedule at must use HH:MM.")
		if not all(isinstance(day, str) and day in DAY_NUMBERS for day in days):
			raise ValueError(f"reports.{report_name}.schedule has an invalid day.")
		hour, minute = (int(part) for part in time_text.split(":"))
		for day in days:
			slot = (DAY_NUMBERS[day], hour, minute)
			if slot in slots:
				raise ValueError(f"reports.{report_name}.schedule contains a duplicate slot.")
			slots.add(slot)
	result = frozenset(slots)
	return result


#============================================
def load_sections(value: object, terms: tuple[str, ...], report_name: str) -> dict[str, frozenset[str]]:
	"""Validate optional term-to-CRN section selection."""
	if value is None:
		return {}
	sections = require_mapping(value, f"reports.{report_name}.sections")
	result = {}
	for term_code, crns in sections.items():
		if not isinstance(term_code, str) or term_code not in terms:
			raise ValueError(f"reports.{report_name}.sections has an unknown term.")
		result[term_code] = frozenset(require_string_list(
			crns, f"reports.{report_name}.sections.{term_code}", CRN_RE,
		))
	return result


#============================================
def load_reports(path: str) -> dict[str, Report]:
	"""Load and validate the local report configuration."""
	with open(path, encoding="utf-8") as file_handle:
		loader = None
		try:
			loader = ConfigLoader(file_handle)
			data = loader.get_single_data()
		except yaml.YAMLError as exc:
			raise ValueError(f"Invalid YAML in {path}: {exc}") from exc
		finally:
			if loader is not None:
				loader.dispose()
	root = require_mapping(data, "Configuration")
	if set(root) != {"reports"}:
		raise ValueError("Configuration requires only the reports mapping.")
	report_mappings = require_mapping(root["reports"], "reports")
	if not report_mappings:
		raise ValueError("reports must contain at least one report.")
	reports = {}
	for report_name, settings in report_mappings.items():
		if (not isinstance(report_name, str) or len(report_name) > 64
				or REPORT_NAME_RE.fullmatch(report_name) is None):
			raise ValueError("Report names must use lowercase letters, digits, and underscores.")
		settings_mapping = require_mapping(settings, f"reports.{report_name}")
		allowed_fields = {"terms", "subjects", "recipients", "sections", "schedule"}
		if not set(settings_mapping).issubset(allowed_fields):
			raise ValueError(f"reports.{report_name} has an unknown field.")
		required_fields = {"terms", "subjects", "recipients", "schedule"}
		if not required_fields.issubset(settings_mapping):
			raise ValueError(f"reports.{report_name} is missing a required field.")
		terms = require_string_list(settings_mapping["terms"], f"reports.{report_name}.terms", TERM_CODE_RE)
		subjects = require_string_list(settings_mapping["subjects"], f"reports.{report_name}.subjects", SUBJECT_RE)
		recipients = require_string_list(
			settings_mapping["recipients"], f"reports.{report_name}.recipients",
			re.compile(r"[^@\s]+@[^@\s]+"),
		)
		if not set(recipients).issubset(course_scheduling.email_sender.ALLOWED_RECIPIENTS):
			raise ValueError(f"reports.{report_name} contains an unapproved recipient.")
		sections = load_sections(settings_mapping.get("sections"), terms, report_name)
		schedule = load_schedule(settings_mapping["schedule"], report_name)
		reports[report_name] = Report(terms, subjects, recipients, sections, schedule)
	return reports
