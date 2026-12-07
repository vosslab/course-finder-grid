"""Download regular-term course sections and write a semester comparison workbook."""

# Standard Library
import re
import pathlib
import argparse
import datetime
import tempfile
import subprocess

# PIP3 modules
import requests
import lxml.html

# local repo modules
import course_scheduling.term_code
import course_scheduling.html_tokens
import course_scheduling.banner_http
import course_scheduling.course_label
import course_scheduling.course_filter
import course_scheduling.banner_parser
import course_scheduling.comparison_writer
import course_scheduling.semester_comparison


#============================================

def regular_term(value: str) -> str:
	"""Accept a six-digit Banner regular term code."""
	# ASVS 2.2.1: allow only regular term codes before making network requests.
	if not re.fullmatch(r"[1-9][0-9]{3}(10|20|30)", value):
		raise argparse.ArgumentTypeError("term must be six ASCII digits ending in 10, 20, or 30")
	return value


#============================================

def subject_codes(value: str) -> list[str]:
	"""Parse a comma-separated list of Course Finder subject codes."""
	subjects = [subject.strip() for subject in value.split(",")]
	if any(not re.fullmatch(r"[A-Z]{2,8}", subject) for subject in subjects):
		raise argparse.ArgumentTypeError("subject codes must contain 2-8 uppercase ASCII letters")
	return subjects


#============================================

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
	"""Parse and validate inputs before downloading any term."""
	parser = argparse.ArgumentParser(
		description="Compare a semester with the same semester in the previous two years.",
		epilog="Example: -t 202810 compares Fall 2027 with Fall 2025 and Fall 2026.",
	)
	parser.add_argument(
		"-t", "--term", required=True, type=regular_term, metavar="TERM_CODE",
		help="semester you are planning (202810 is Fall 2027)",
	)
	parser.add_argument(
		"-s", "--subject", action="extend", type=subject_codes, metavar="SUBJECTS",
		help="comma-separated subject codes, e.g. BIOL,BCHM,CHEM (default: BIOL,PHYS,CHEM,BCHM)",
	)
	parser.add_argument(
		"-o", "--output", type=pathlib.Path,
		help="workbook path (default: output/<term>_schedule_comparison-<date>.xlsx)",
	)
	args = parser.parse_args(argv)
	try:
		args.terms = [regular_term(str(int(args.term) - offset)) for offset in (200, 100, 0)]
	except argparse.ArgumentTypeError as exc:
		parser.error(f"historical semester is invalid: {exc}")
	if args.subject and len(set(args.subject)) != len(args.subject):
		parser.error("subjects must be distinct")
	if args.output is not None and args.output.suffix.lower() != ".xlsx":
		parser.error("output must have an .xlsx extension")
	return args


#============================================

def parse_subject_rows(html_text: str, term: str, subject: str, input_path: pathlib.Path) -> list[dict]:
	"""Validate response identity and retain every raw section, including TBA/online."""
	root = lxml.html.fromstring(html_text)
	text = " ".join(" ".join(root.itertext()).split())
	labels = re.findall(r"Searching:\s*((?:Fall|Spring|Summer)\s+[0-9]{4})\b", text)
	expected = course_scheduling.term_code.term_code_to_label(term).replace("_", " ")
	if not labels or set(labels) != {expected}:
		raise ValueError(f"expected result heading Searching: {expected}")
	boxes = root.xpath("//div[contains(concat(' ',normalize-space(@class),' '),' courseResultsBox ')]")
	# Live results include field controls and subject headers using the section-box class.
	boxes = [box for box in boxes
		if "selectedTermHead" not in box.get("class", "").split()
		and box.get("id") != "subjectHd"]
	empty_message = "No classes were found that meet your search criteria."
	if not boxes:
		if empty_message in text:
			return []
		raise ValueError("response contains neither course sections nor the verified empty-result message")
	if empty_message in text:
		raise ValueError("response contains both course sections and an empty-result message")
	identities = set()
	# ASVS 2.2.1: reject incomplete or unexpected source identities rather than omit them.
	for box in boxes:
		element = course_scheduling.html_tokens.find_data_value_element(box, "Class")
		label = course_scheduling.html_tokens.extract_text(element)
		match = re.fullmatch(course_scheduling.course_label.LABEL_PATTERN, label)
		if match is None or match.group(1) != subject:
			raise ValueError(f"invalid section identity or unexpected subject: {label!r}")
		identity = (match.group(1), match.group(2) + match.group(3), match.group(4))
		if identity in identities:
			raise ValueError(f"duplicate section identity: {label}")
		identities.add(identity)
	input_path.write_text(html_text, encoding="utf-8")
	filter_spec = course_scheduling.course_filter.FilterSpec()
	unused_classes, rows, unused_debug = (
		course_scheduling.banner_parser.load_and_parse_class_data_from_file(str(input_path), filter_spec)
	)
	if len(rows) != len(boxes):
		raise ValueError("not every course result box produced a raw section")
	return rows


#============================================

def load_subject_rows(term: str, subject: str, input_path: pathlib.Path) -> list[dict]:
	"""Fetch one term/subject in an isolated session without shared diagnostic files."""
	try:
		with requests.Session() as session:
			course_scheduling.banner_http.get_search_page(session, term)
			payload = course_scheduling.banner_http.build_post_payload(term, [subject])
			response = course_scheduling.banner_http.post_results(session, term, payload)
			response.raise_for_status()
		rows = parse_subject_rows(response.text, term, subject, input_path)
	except (requests.RequestException, ValueError, lxml.etree.ParserError) as exc:
		raise RuntimeError(f"Course Finder {term}/{subject}: {exc}") from exc
	return rows


#============================================

def load_terms(terms: list[str], subjects: list[str]) -> tuple[dict, dict]:
	"""Download all pairs privately and record completion times in UTC."""
	term_rows = {}
	retrieved_at = {}
	with tempfile.TemporaryDirectory(prefix="semester_comparison_") as directory:
		for term in terms:
			rows = []
			for subject in subjects:
				input_path = pathlib.Path(directory) / f"{term}_{subject}.html"
				rows.extend(load_subject_rows(term, subject, input_path))
			term_rows[term] = rows
			retrieved_at[term] = datetime.datetime.now(datetime.timezone.utc)
	return term_rows, retrieved_at


#============================================

def default_output_path(term: str) -> pathlib.Path:
	"""Build the dated comparison filename below the Git repository output directory."""
	repo_root = subprocess.check_output(
		["git", "rev-parse", "--show-toplevel"], cwd=pathlib.Path(__file__).parent, text=True,
	).strip()
	label = course_scheduling.term_code.term_code_to_label(term)
	date = datetime.datetime.now().strftime("%Y_%m_%d")
	output_path = pathlib.Path(repo_root) / "output" / f"{label}_schedule_comparison-{date}.xlsx"
	return output_path


#============================================

def main(argv: list[str] | None = None) -> None:
	"""Fetch the requested semesters and print the completed workbook path."""
	args = parse_args(argv)
	subjects = args.subject or ["BIOL", "PHYS", "CHEM", "BCHM"]
	output_path = args.output if args.output is not None else default_output_path(args.term)
	term_rows, retrieved_at = load_terms(args.terms, subjects)
	rows = course_scheduling.semester_comparison.compare_sections(args.term, term_rows)
	output_path.parent.mkdir(parents=True, exist_ok=True)
	course_scheduling.comparison_writer.write_comparison_workbook(
		output_path, args.terms, retrieved_at, rows, subjects,
	)
	print(output_path)


if __name__ == "__main__":
	main()
