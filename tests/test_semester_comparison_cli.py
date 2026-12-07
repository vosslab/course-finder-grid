"""Protect semester comparison inputs and workbook output through the CLI."""

# Standard Library
import pathlib

# PIP3 modules
import pytest
import requests
import openpyxl

# local repo modules
import course_scheduling.term_code
import course_scheduling.banner_http
import course_scheduling.comparison_cli


#============================================

def result_html(term: str, subject: str, when: str = "TBA") -> str:
	"""Build one minimal genuine-shaped result with complete identity."""
	label = course_scheduling.term_code.term_code_to_label(term).replace("_", " ")
	html = f"<html><h2>Searching: {label}</h2><div class='courseResultsBox'>"
	for key, value in (("Class", f"{subject} 301-01"), ("Title", "Example"), ("When / Where", when)):
		html += f"<div><div class='dataLabel'>{key}</div><div class='dataValue'>{value}</div></div>"
	html += "</div></html>"
	return html


#============================================

def response_with(body: str, status: int = 200) -> requests.Response:
	"""Return an offline response for the existing POST seam."""
	response = requests.Response()
	response.status_code = status
	response._content = body.encode("utf-8")
	response.encoding = "utf-8"
	return response


#============================================

@pytest.mark.parametrize("when", ["TBA", "ONLINE"])
def test_raw_loader_preserves_sections_without_meetings(tmp_path: pathlib.Path, when: str) -> None:
	"""Missing parsed meetings must never erase online/TBA sections from comparison."""
	html = "<div class='courseResultsBox clearfix selectedTermHead'>Show/hide fields</div>"
	html += "<div class='courseResultsBox clearfix accordion-toggle arrowOpen' id='subjectHd'>Biology</div>"
	html += result_html("202810", "BIOL", when)
	rows = course_scheduling.comparison_cli.parse_subject_rows(
		html, "202810", "BIOL", tmp_path / "source.html",
	)
	assert len(rows) == 1
	assert rows[0]["Label"] == "BIOL 301-01"
	assert rows[0]["When_Where"] == when


#============================================

def test_verified_empty_result_requires_matching_term(tmp_path: pathlib.Path) -> None:
	"""A verified absence is data; a generic or stale page is a failure."""
	html = "<h2>Searching: Fall 2027</h2><p>No classes were found that meet your search criteria.</p>"
	assert course_scheduling.comparison_cli.parse_subject_rows(
		html, "202810", "BIOL", tmp_path / "source.html",
	) == []
	with pytest.raises(ValueError, match="Searching: Fall 2026"):
		course_scheduling.comparison_cli.parse_subject_rows(html, "202710", "BIOL", tmp_path / "source.html")


#============================================

@pytest.mark.parametrize("failure", ["wrong_subject", "missing_class", "duplicate", "unknown_empty"])
def test_invalid_results_fail_closed(tmp_path: pathlib.Path, failure: str) -> None:
	"""Unrecognized or partial source data must not become a plausible comparison."""
	html = result_html("202810", "BIOL")
	if failure == "wrong_subject":
		html = html.replace("BIOL 301-01", "CHEM 301-01")
	elif failure == "missing_class":
		html = html.replace("dataLabel'>Class", "dataLabel'>Other")
	elif failure == "duplicate":
		html += result_html("202810", "BIOL")
	else:
		html = "<h2>Searching: Fall 2027</h2><p>No results available</p>"
	with pytest.raises(ValueError):
		course_scheduling.comparison_cli.parse_subject_rows(html, "202810", "BIOL", tmp_path / "source.html")


#============================================

@pytest.mark.parametrize("arguments", [
	["-t", "202811"], ["-t", "\uFF12\uFF10\uFF12\uFF18\uFF11\uFF10"],
	["-t", "202810", "-s", "BIOL/../CHEM"],
	["-t", "202810", "-o", "output.csv"],
])
def test_invalid_cli_arguments_exit_before_network(arguments: list[str]) -> None:
	"""Malformed terms, unsafe subjects, and invalid output paths fail at entry."""
	with pytest.raises(SystemExit) as exc:
		course_scheduling.comparison_cli.parse_args(arguments)
	assert exc.value.code == 2


#============================================

@pytest.mark.parametrize(("subject_args", "subjects"), [
	([], ["BIOL", "PHYS", "CHEM", "BCHM"]),
	(["-s", "BIOL,BCHM,CHEM"], ["BIOL", "BCHM", "CHEM"]),
])
def test_cli_builds_comparison_offline(
	monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path, capsys: pytest.CaptureFixture,
	subject_args: list[str], subjects: list[str],
) -> None:
	"""The command visits the three matching terms for the selected subjects."""
	calls = []
	def fake_get(session: requests.Session, term: str) -> str:
		"""Keep session establishment offline."""
		return "<form></form>"
	def fake_post(session: requests.Session, term: str, payload: list) -> requests.Response:
		"""Return source HTML for the requested pair."""
		subject = dict(payload)["SUBJ"]
		calls.append((term, subject))
		return response_with(result_html(term, subject))
	monkeypatch.setattr(course_scheduling.banner_http, "get_search_page", fake_get)
	monkeypatch.setattr(course_scheduling.banner_http, "post_results", fake_post)
	output = tmp_path / "output" / "comparison.xlsx"
	monkeypatch.setattr(course_scheduling.comparison_cli, "default_output_path", lambda term: output)
	course_scheduling.comparison_cli.main(["-t", "202810"] + subject_args)
	assert calls == [(term, subject) for term in ["202610", "202710", "202810"]
		for subject in subjects]
	assert capsys.readouterr().out.strip() == str(output)
	workbook = openpyxl.load_workbook(output)
	assert workbook.sheetnames == ["Summary", "Offering Changes", "Previously Offered", *subjects, "Source Data"]
	workbook.close()


#============================================

@pytest.mark.parametrize("failure", ["http", "wrong_term"])
def test_failed_pair_preserves_existing_output_and_shared_error(
	monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path, failure: str,
) -> None:
	"""An unusable source pair must not replace prior output or shared diagnostics."""
	monkeypatch.chdir(tmp_path)
	output = tmp_path / "comparison.xlsx"
	output.write_bytes(b"previous workbook")
	error = tmp_path / "error_500.html"
	error.write_text("existing diagnostic", encoding="utf-8")
	def fake_get(session: requests.Session, term: str) -> str:
		"""Keep the GET offline."""
		return "<form></form>"
	def fake_post(session: requests.Session, term: str, payload: list) -> requests.Response:
		"""Fail HTTP or return a stale term while preserving the requested subject."""
		status = 500 if failure == "http" else 200
		return response_with(result_html("202510", "BIOL"), status)
	monkeypatch.setattr(course_scheduling.banner_http, "get_search_page", fake_get)
	monkeypatch.setattr(course_scheduling.banner_http, "post_results", fake_post)
	with pytest.raises(RuntimeError, match="202610/BIOL"):
		course_scheduling.comparison_cli.main(["-t", "202810", "-s", "BIOL", "-o", str(output)])
	assert output.read_bytes() == b"previous workbook"
	assert error.read_text(encoding="utf-8") == "existing diagnostic"
