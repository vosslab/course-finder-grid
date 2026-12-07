"""Write a compact, sortable semester comparison with expandable source details."""

# Standard Library
import os
import pathlib
import datetime
import tempfile
import textwrap

# PIP3 modules
import openpyxl
import openpyxl.styles
import openpyxl.utils

# local repo modules
import course_scheduling.term_code
import course_scheduling.semester_comparison


#============================================

def _term_label(term: str) -> str:
	"""Return the existing Banner label with readable spaces."""
	label = course_scheduling.term_code.term_code_to_label(term).replace('_', ' ')
	return label


#============================================

def _write_row(
	sheet: openpyxl.worksheet.worksheet.Worksheet,
	row_number: int,
	values: list,
	bold: bool = False,
) -> None:
	"""Write source strings as literal text, retaining native numbers and times."""
	for column, value in enumerate(values, start=1):
		cell = sheet.cell(row=row_number, column=column, value=value)
		if isinstance(value, str):
			# ASVS 1.2.10: explicit string cells cannot execute source text as formulas.
			cell.data_type = 's'
		cell.font = openpyxl.styles.Font(
			name='Atkinson Hyperlegible Next', size=11, color='000000', bold=bold,
		)
		cell.alignment = openpyxl.styles.Alignment(vertical='top', wrap_text=True)
		if isinstance(value, datetime.time):
			cell.number_format = 'h:mm AM/PM'


#============================================

def write_comparison_workbook(
	output_path: pathlib.Path,
	terms: list[str],
	retrieved_at: dict[str, datetime.datetime],
	rows: list[course_scheduling.semester_comparison.SectionComparison],
) -> None:
	"""Write the comparison and atomically replace the requested workbook.

	Args:
		output_path: Destination XLSX file; its parent directory must exist.
		terms: Ordered Banner term codes, ending with the target term.
		retrieved_at: Aware UTC retrieval timestamps keyed by term code.
		rows: Already ordered section comparisons to display.
	"""
	workbook = openpyxl.Workbook()
	sheet = workbook.active
	sheet.title = 'List'
	_write_row(sheet, 1, [
		'Course Finder source',
		'https://banner.roosevelt.edu/ssbprod/bwskzenr.P_CourseFinder',
	])
	for row_number, term in enumerate(terms, start=2):
		timestamp = retrieved_at[term].astimezone(datetime.UTC)
		_write_row(sheet, row_number, [
			f'{term} - {_term_label(term)}',
			f'Retrieved {timestamp:%Y-%m-%d %H:%M:%S} UTC',
		])

	header_row = len(terms) + 3
	headers = ['Course', 'Title', 'Availability', 'Schedule change']
	headers.extend(_term_label(term) for term in terms)
	visible_count = len(headers)
	headers.extend([
		'Subject', 'Course number', 'Section code', 'Target sections',
		'Last offered', 'Target first start',
	])
	for term in terms:
		headers.extend(f'{_term_label(term)} {field}' for field in (
			'Campus', 'Enrolled / capacity', 'Instructor', 'When / Where',
		))
	_write_row(sheet, header_row, headers, bold=True)

	changed_states = (
		'Meeting added', 'Meeting removed', 'Days changed', 'Time changed',
		'Days and times changed', 'Meeting patterns changed', 'Online/TBA transition',
	)
	visible_widths = [20, 30, 18, 26] + [34] * len(terms)
	availability_color = {'Missing course': 'FFCCCC', 'Missing section': 'FFFFCC'}
	for row_number, comparison in enumerate(rows, start=header_row + 1):
		values = [
			comparison.label, comparison.title, comparison.availability,
			comparison.schedule_change,
		]
		for term in terms:
			offering = comparison.offerings.get(term)
			values.append('Absent' if offering is None else offering.schedule_text)
		last_offered = None
		if comparison.last_offered is not None:
			last_offered = f'{comparison.last_offered} - {_term_label(comparison.last_offered)}'
		values.extend([
			comparison.subject, comparison.course_number, comparison.section,
			comparison.target_section_count, last_offered, comparison.target_first_start,
		])
		for term in terms:
			offering = comparison.offerings.get(term)
			if offering is None:
				values.extend([None, None, None, None])
			else:
				values.extend([
					offering.campus, offering.enrollment, offering.instructor, offering.when_where,
				])
		_write_row(sheet, row_number, values)
		if comparison.availability in availability_color:
			sheet.cell(row_number, 3).fill = openpyxl.styles.PatternFill(
				fill_type='solid', fgColor=availability_color[comparison.availability],
			)
		if any(comparison.schedule_change.startswith(state) for state in changed_states):
			sheet.cell(row_number, 4).fill = openpyxl.styles.PatternFill(
				fill_type='solid', fgColor='FFECCC',
			)
		line_count = max(
			sum(max(1, len(textwrap.wrap(line, width=int(width) - 2)))
				for line in str(value).split('\n'))
			for value, width in zip(values[:visible_count], visible_widths)
		)
		sheet.row_dimensions[row_number].height = max(30, line_count * 16)

	sheet.freeze_panes = f'C{header_row + 1}'
	last_column = openpyxl.utils.get_column_letter(len(headers))
	sheet.auto_filter.ref = f'A{header_row}:{last_column}{sheet.max_row}'
	for column, width in enumerate(visible_widths, start=1):
		sheet.column_dimensions[openpyxl.utils.get_column_letter(column)].width = width
	first_detail = openpyxl.utils.get_column_letter(visible_count + 1)
	sheet.column_dimensions.group(first_detail, last_column, outline_level=1, hidden=True)
	sheet.column_dimensions[first_detail].width = 26
	sheet.column_dimensions[openpyxl.utils.get_column_letter(visible_count)].collapsed = True
	sheet.sheet_properties.outlinePr.summaryRight = False
	sheet.sheet_properties.outlinePr.showOutlineSymbols = True
	sheet.sheet_view.showOutlineSymbols = True

	# Publish only a complete XLSX, preserving an earlier report if saving fails.
	file_descriptor, temporary_name = tempfile.mkstemp(
		dir=output_path.parent, prefix=f'.{output_path.name}.', suffix='.xlsx',
	)
	os.close(file_descriptor)
	temporary_path = pathlib.Path(temporary_name)
	try:
		workbook.save(temporary_path)
		os.replace(temporary_path, output_path)
	finally:
		workbook.close()
		temporary_path.unlink(missing_ok=True)
