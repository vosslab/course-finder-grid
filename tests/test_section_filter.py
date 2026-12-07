"""Tests for report-scoped Course Reference Number filtering."""

# Standard Library
import csv
import re
import pathlib

# PIP3 modules
import pytest

# local repo modules
import course_scheduling.banner_parser
import course_scheduling.change_detect
import course_scheduling.course_filter
import course_scheduling.html_courses
import course_scheduling.schedule_colors


#============================================

def course_box(crn: str, section: str) -> str:
	"""Build one minimal Course Finder result box for parser tests."""
	html = (
		'\n<div class="courseResultsBox">\n'
		'  <div><div class="dataLabel">Class</div>'
		f'<div class="dataValue">MATH 121-{section}</div></div>\n'
		'  <div><div class="dataLabel">Title</div><div class="dataValue">Calculus</div></div>\n'
		f'  <div><div class="dataLabel">CRN</div><div class="dataValue">{crn}</div></div>\n'
		'  <div><div class="dataLabel">When / Where</div>'
		'<div class="dataValue">M 9:00 AM - 10:00 AM</div></div>\n'
		'  <div><div class="dataLabel">Enrolled</div><div class="dataValue">10 / 20</div></div>\n'
		'</div>\n'
	)
	return html


#============================================

def test_crn_filter_excludes_rows_from_every_parser_output(tmp_path: pathlib.Path) -> None:
	"""A report CRN allowlist excludes the other section from raw and grid data."""
	html_path = tmp_path / "math.html"
	html_path.write_text(course_box("11111", "01") + course_box("22222", "02"))
	filter_spec = course_scheduling.course_filter.FilterSpec(crns=frozenset({"11111"}))
	classes, raw_rows, lab_rows = course_scheduling.banner_parser.load_and_parse_class_data_from_file(
		str(html_path), filter_spec
	)
	assert [row["CRN"] for row in raw_rows] == ["11111"]
	assert [row["Section"] for row in lab_rows] == ["01"]
	assert [course["section"] for course in classes] == ["01"]


#============================================

def test_alphabetic_section_reaches_the_schedule_grid(tmp_path: pathlib.Path) -> None:
	"""Keep the course suffix and multi-letter section in a Banner grid label."""
	label = "ALH 342A-NMH"
	html_path = tmp_path / "alh.html"
	html_path.write_text(course_box("11111", "01").replace("MATH 121-01", label))
	filters = course_scheduling.course_filter.FilterSpec(subjects=["ALH"], number=[300])
	grid_rows, raw_rows, _, _ = course_scheduling.html_courses.load_grid_rows([str(html_path)], filters)
	assert [row["Label"] for row in raw_rows] == [label]
	assert [row["Label"] for row in grid_rows] == ["ALH\n342A-NMH"]
	color = course_scheduling.schedule_colors.label_to_pastel_hex(grid_rows[0]["Label"])
	assert re.fullmatch(r"[0-9a-f]{6}", color) is not None


#============================================

def test_missing_scoped_snapshot_seeds_without_course_alert(
		monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
	"""A new report scope seeds its first snapshot without reporting existing sections."""
	def write_snapshot(_term: str, _subject: str, work_dir: str,
			_crns: frozenset[str] | None = None) -> str:
		path = tmp_path / "BIOL_202810.csv"
		with path.open("w", newline="") as handle:
			writer = csv.DictWriter(handle, fieldnames=["CRN", "Label", "Enrolled"])
			writer.writeheader()
			writer.writerow({"CRN": "11111", "Label": "BIOL 101", "Enrolled": "20 / 20"})
		return str(path)

	monkeypatch.setattr(course_scheduling.change_detect, "download_and_parse_subject", write_snapshot)
	result = course_scheduling.change_detect.check_for_changes(
		"202810", ["BIOL"], str(tmp_path), {"202810": {}}, True,
		cache_dir=str(tmp_path / "cache"), crns=frozenset({"11111"}), seed_missing=True,
	)
	changed_subjects, _details, all_changed_subjects, unavailable_subjects = result
	assert changed_subjects == []
	assert all_changed_subjects == ["BIOL"]
	assert unavailable_subjects == []
