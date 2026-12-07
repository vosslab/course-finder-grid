"""Protect spreadsheet source fidelity, review layout, and atomic publication."""

# Standard Library
import pathlib
import datetime

# PIP3 modules
import pytest
import openpyxl

# local repo modules
import course_scheduling.comparison_writer
import course_scheduling.semester_comparison


#============================================

def make_comparison(
	availability: str, schedule_change: str,
) -> course_scheduling.semester_comparison.SectionComparison:
	"""Build a section whose source fields expose formula and identifier coercion."""
	offering = course_scheduling.semester_comparison.SectionOffering(
		title='=SOURCE TITLE', campus=None, enrollment='01 / 025',
		instructor='+SOURCE NAME', when_where='@SOURCE ROOM',
		schedule_text='MW 9:00 AM-10:15 AM\nF 9:00 AM-9:50 AM',
	)
	comparison = course_scheduling.semester_comparison.SectionComparison(
		label='BIOL 301A-01', subject='BIOL', course_number='301A', section='01',
		title='=SOURCE TITLE', availability=availability, schedule_change=schedule_change,
		target_section_count=2, last_offered='202620', target_first_start=datetime.time(9),
		offerings={'202620': offering, '202720': offering},
	)
	return comparison


#============================================

def test_workbook_roundtrip_preserves_source_and_expandable_details(tmp_path: pathlib.Path) -> None:
	"""Opening the report must preserve sortable types, source text, and its compact view."""
	output = tmp_path / 'comparison.xlsx'
	terms = ['202620', '202630', '202720']
	timestamps = {term: datetime.datetime(2026, 12, 7, 14, tzinfo=datetime.UTC) for term in terms}
	row = make_comparison('Section not scheduled', 'Online/TBA transition')
	course_scheduling.comparison_writer.write_comparison_workbook(output, terms, timestamps, [row], ['BIOL'])
	workbook = openpyxl.load_workbook(output)
	assert workbook.sheetnames == ['Summary', 'Offering Changes', 'Previously Offered', 'BIOL', 'Source Data']
	assert workbook.active.title == 'Summary'
	sheet = workbook['BIOL']
	first_column, header_row, last_column, last_row = openpyxl.utils.range_boundaries(sheet.auto_filter.ref)
	assert (first_column, last_column, last_row) == (1, sheet.max_column, sheet.max_row)
	source = workbook['Source Data']
	assert source['B1'].hyperlink.target.endswith('bwskzenr.P_CourseFinder')
	assert ('202620', 'Spring 2026', '2026-12-07 14:00:00') in list(source.values)
	visible_headers = [
		'Course number', 'Section code', 'Title', 'Availability', 'Schedule change',
		'Spring 2026', 'Summer 2026', 'Spring 2027',
	]
	headers = [cell.value for cell in sheet[header_row]]
	assert headers[:len(visible_headers)] == visible_headers
	assert sheet.freeze_panes == f'D{header_row + 1}'
	cells = dict(zip(headers, sheet[header_row + 1]))
	assert cells['Summer 2026'].value == 'Absent'
	assert cells['Course number'].value == '301A'
	assert cells['Section code'].value == '01'
	assert cells['Course number'].data_type == cells['Section code'].data_type == 's'
	assert cells['Last offered'].value == '202620 - Spring 2026'
	assert cells['Target first start'].value == datetime.time(9)
	assert cells['Spring 2026 Campus'].value is None
	assert cells['Spring 2026 Enrolled / capacity'].value == '01 / 025'
	assert cells['Summer 2026 Campus'].value is None
	expected_text = {
		'Title': '=SOURCE TITLE',
		'Spring 2026 Instructor': '+SOURCE NAME',
		'Spring 2026 When / Where': '@SOURCE ROOM',
	}
	for header, value in expected_text.items():
		assert cells[header].value == value
		assert cells[header].data_type == 's'
	assert sheet.sheet_properties.outlinePr.summaryRight is False
	assert sheet.sheet_properties.outlinePr.showOutlineSymbols is True
	visible_edge = openpyxl.utils.get_column_letter(len(visible_headers))
	assert sheet.column_dimensions[visible_edge].collapsed is True
	group, = [dimension for dimension in sheet.column_dimensions.values() if dimension.hidden]
	assert (group.min, group.max, group.outlineLevel) == (len(visible_headers) + 1, last_column, 1)
	assert not sheet.merged_cells.ranges
	workbook.close()


#============================================

def test_only_status_cells_receive_palette_highlights(tmp_path: pathlib.Path) -> None:
	"""Highlights should identify actionable statuses without coloring unrelated evidence."""
	rows = [
		make_comparison('Course not scheduled', 'Not applicable'),
		make_comparison('Section not scheduled', 'Time changed'),
		make_comparison('Present', 'Unchanged'),
		make_comparison('Present', 'Review required'),
		make_comparison('Present', 'Meeting patterns changed (net +1)'),
		make_comparison('Present', 'Online/TBA transition'),
	]
	rows[0].last_offered = None
	rows[0].target_first_start = None
	output = tmp_path / 'comparison.xlsx'
	course_scheduling.comparison_writer.write_comparison_workbook(
		output, ['202720'], {'202720': datetime.datetime(2026, 12, 7, tzinfo=datetime.UTC)}, rows, ['BIOL'],
	)
	workbook = openpyxl.load_workbook(output)
	sheet = workbook['BIOL']
	header_row = openpyxl.utils.range_boundaries(sheet.auto_filter.ref)[1]
	headers = [cell.value for cell in sheet[header_row]]
	colored = {
		(index, header): cell.fill.fgColor.rgb[-6:]
		for index, row in enumerate(sheet.iter_rows(min_row=header_row + 1))
		for header, cell in zip(headers, row)
		if cell.fill.fill_type == 'solid'
	}
	assert colored == {
		(0, 'Availability'): 'FFCCCC', (1, 'Availability'): 'FFFFCC',
		(1, 'Schedule change'): 'FFECCC', (4, 'Schedule change'): 'FFECCC',
		(5, 'Schedule change'): 'FFECCC',
	}
	values = dict(zip(headers, (cell.value for cell in sheet[header_row + 1])))
	assert values['Last offered'] is None
	assert values['Target first start'] is None
	assert all(cell.font.color.rgb == '00000000' for row in sheet for cell in row if cell.value)
	workbook.close()


#============================================
def test_workbook_reports_format_and_campus_changes_independently(tmp_path: pathlib.Path) -> None:
	"""The same course can change format, and each campus has its own availability."""
	def row(label: str, when_where: str, attributes: str = '', enrollment: str = '12 / 20') -> dict:
		"""Represent a Banner section before comparison."""
		subject, number_section = label.split()
		number, section = number_section.split('-')
		return {
			'Label': label, 'Subject': subject, 'Course_Number': int(number), 'Section': section,
			'Title': f'{subject} {number} Title', 'Attributes': attributes, 'When_Where': when_where,
			'Campus': None, 'Instructor': '', 'Enrolled': enrollment,
		}

	term_rows = {
		'202610': [
			row('BIOL 456-17', 'SA 9:30 AM - 12:00 PM / ZOOM', 'Remote'),
			row('BIOL 330-01', 'TBA'),
		],
		'202710': [
			row('BIOL 456-98', 'Online Course', 'Online'),
			row('BIOL 330-01', 'TBA', enrollment='17 / 20'),
			row('BIOL 330-02', 'TBA', enrollment='3 / 12'),
			row('CHEM 240-01', 'M 9:00 AM - 10:00 AM / WB 1214', 'Face to Face'),
		],
		'202810': [
			row('BIOL 456-98', 'Online Course', 'Online'),
			row('CHEM 240-01', 'M 10:00 AM - 11:00 AM / SCH 612', 'Hybrid Course'),
			row('CHEM 240-02', 'W 10:00 AM - 11:00 AM / SCH 612', 'Hybrid Course'),
		],
	}
	rows = course_scheduling.semester_comparison.compare_sections('202810', term_rows)
	assert [(item.label, item.availability, item.schedule_change) for item in rows if '456-' in item.label] == [
		('BIOL 456-17', 'Section not scheduled', 'Not applicable'), ('BIOL 456-98', 'Continuing', 'Unchanged'),
	]
	output = tmp_path / 'comparison.xlsx'
	stamps = dict.fromkeys(term_rows, datetime.datetime(2026, 12, 7, tzinfo=datetime.UTC))
	course_scheduling.comparison_writer.write_comparison_workbook(
		output, list(term_rows), stamps, rows, ['BIOL', 'CHEM', 'PHYS'],
	)
	workbook = openpyxl.load_workbook(output)
	summary = workbook['Summary']
	assert summary.auto_filter.ref == summary.dimensions
	header, *totals = summary.values
	assert header == ('Metric', 'BIOL', 'CHEM', 'PHYS', 'Total')
	assert all(isinstance(value, int) for row in totals for value in row[1:])
	metrics = {name: values for name, *values in totals}
	assert metrics['Fall 2027 sections'] == [1, 2, 0, 3]
	assert metrics['Draft sections also offered in Fall 2026'] == [1, 1, 0, 2]
	assert metrics['Draft sections back after skipping Fall 2026'] == [0, 0, 0, 0]
	assert metrics['Draft sections with no prior offering in this comparison'] == [0, 1, 0, 1]
	assert metrics['Previously offered sections absent from draft'] == [3, 0, 0, 3]
	assert metrics['Previously offered courses with zero draft sections'] == [1, 0, 0, 1]
	assert metrics['Courses with format changes'] == [1, 0, 0, 1]
	review = workbook['Offering Changes']
	assert review.auto_filter.ref == review.dimensions
	header, *changes = review.values
	assert header[:3] == ('Subject', 'Course number', 'Title')
	assert ('BIOL', '456', 'BIOL 456 Title', 'Fall 2025', 'Fall 2026', 'Remote -> Online', None, None,
		'1 (17) -> 1 (98)') in changes
	chem_changes = [values[3:] for values in changes if values[:2] == ('CHEM', '240')]
	assert chem_changes == [
		('Fall 2026', 'Fall 2027', None, 'Chicago', 'Course not scheduled', '1 (01) -> 0'),
		('Fall 2026', 'Fall 2027', None, 'Schaumburg', 'Added', '0 -> 2 (01, 02)'),
	]
	previously_offered = list(workbook['Previously Offered'].values)
	assert previously_offered[1:] == [('BIOL', '330', 'BIOL 330 Title', 'Fall 2026', 1, 2, 0, 20, 32)]
	assert workbook['CHEM'].max_row == 3
	assert workbook['PHYS'].max_row == 1
	workbook.close()


#============================================

def test_save_failure_preserves_existing_output(
	tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
	"""A partial save must never replace the previous usable report or leave temporary files."""
	output = tmp_path / 'comparison.xlsx'
	output.write_bytes(b'existing report')

	def fail_save(self: openpyxl.Workbook, filename: pathlib.Path) -> None:
		pathlib.Path(filename).write_bytes(b'partial report')
		raise OSError('disk full')

	monkeypatch.setattr(openpyxl.Workbook, 'save', fail_save)
	with pytest.raises(OSError, match='disk full'):
		course_scheduling.comparison_writer.write_comparison_workbook(
			output, ['202720'],
			{'202720': datetime.datetime(2026, 12, 7, tzinfo=datetime.UTC)}, [], ['BIOL'],
		)
	assert output.read_bytes() == b'existing report'
	assert list(tmp_path.iterdir()) == [output]
