"""Check which worksheets are retained in a merged schedule workbook."""

# Standard Library
import pathlib

# PIP3 modules
import pytest
import openpyxl

# local repo modules
import course_scheduling.workbook_builder


#============================================

@pytest.mark.parametrize(("meeting", "expected_tabs"), [
	("M 9:00 AM - 10:00 AM", ["lab_chicago_202720-grid", "raw_table_202720-grid"]),
	("TBA", ["raw_table_202720-grid"]),
	(None, ["No courses"]),
])
def test_workbook_skips_tabs_without_course_data(tmp_path: pathlib.Path, meeting: str | None,
		expected_tabs: list[str]) -> None:
	"""Keep populated labs and raw rows, and describe an entirely empty report."""
	html = "<html></html>"
	if meeting is not None:
		html = (
			'\n<div class="courseResultsBox">\n'
			'  <div><div class="dataLabel">Class</div><div class="dataValue">BIOL 121-01B</div></div>\n'
			'  <div><div class="dataLabel">Title</div><div class="dataValue">Biology Lab</div></div>\n'
			'  <div><div class="dataLabel">When / Where</div>'
			f'<div class="dataValue">{meeting}</div></div>\n'
			'</div>\n'
		)
	html_path = tmp_path / "banner.html"
	html_path.write_text(html, encoding="utf-8")
	output_dir = str(tmp_path / "output")
	builder = course_scheduling.workbook_builder
	configs = builder.default_grid_configs("202720", ["BIOL"], output_dir)
	lab_and_raw = [config for config in configs if config.filter_spec.lab_only or config.raw_table_only]
	path = builder.build_term_workbook_from_html_files(
		"202720", [str(html_path)], lab_and_raw, output_dir
	)
	workbook = openpyxl.load_workbook(path, read_only=True)
	try:
		assert workbook.sheetnames == expected_tabs
		if meeting is None:
			assert workbook.active["A1"].value == "No courses matched the report filters."
	finally:
		workbook.close()
