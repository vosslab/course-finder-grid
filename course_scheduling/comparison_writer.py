"""Write a compact, sortable semester comparison with expandable source details."""

# Standard Library
import os
import pathlib
import datetime
import tempfile
import textwrap
import collections

# PIP3 modules
import openpyxl
import openpyxl.styles
import openpyxl.utils

# local repo modules
import course_scheduling.term_code
import course_scheduling.banner_http
import course_scheduling.full_course_memory
import course_scheduling.semester_comparison

COURSE_NOT_SCHEDULED = course_scheduling.semester_comparison.COURSE_NOT_SCHEDULED
SECTION_NOT_SCHEDULED = course_scheduling.semester_comparison.SECTION_NOT_SCHEDULED
AVAILABILITY_COLORS = {COURSE_NOT_SCHEDULED: 'FFCCCC', SECTION_NOT_SCHEDULED: 'FFFFCC'}
PLAIN_SCHEDULE_STATES = {'Unchanged', 'Not applicable', 'Review required'}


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

def _write_table(
	sheet: openpyxl.worksheet.worksheet.Worksheet,
	headers: list[str],
	body: list[list],
	widths: list[int],
	header_row: int = 1,
) -> None:
	"""Write a sortable table, sizing rows to the visible columns."""
	_write_row(sheet, header_row, headers, bold=True)
	sheet.row_dimensions[header_row].height = 32
	for row_number, values in enumerate(body, start=header_row + 1):
		_write_row(sheet, row_number, values)
		lines = max(
			sum(max(1, len(textwrap.wrap(line, width=width - 2)))
				for line in str(value).split('\n'))
			for value, width in zip(values, widths)
		)
		sheet.row_dimensions[row_number].height = max(22, lines * 16)
	for column, width in enumerate(widths, start=1):
		sheet.column_dimensions[openpyxl.utils.get_column_letter(column)].width = width
	last_column = openpyxl.utils.get_column_letter(len(headers))
	sheet.auto_filter.ref = f'A{header_row}:{last_column}{header_row + len(body)}'


#============================================
def _write_subject(
	sheet: openpyxl.worksheet.worksheet.Worksheet,
	terms: list[str],
	rows: list[course_scheduling.semester_comparison.SectionComparison],
) -> None:
	"""Write one subject's exact sections and collapsible Banner details."""
	headers = ['Course number', 'Section code', 'Title', 'Availability', 'Schedule change']
	headers.extend(_term_label(term) for term in terms)
	visible_count = len(headers)
	headers.extend([
		'Subject', 'Target sections', 'Last offered', 'Target first start',
	])
	for term in terms:
		headers.extend(f'{_term_label(term)} {field}' for field in (
			'Format', 'Campus', 'Enrolled / capacity', 'Instructor', 'When / Where',
		))

	body = []
	for comparison in rows:
		values = [
			comparison.course_number, comparison.section, comparison.title,
			comparison.availability, comparison.schedule_change,
		]
		for term in terms:
			offering = comparison.offerings.get(term)
			values.append('Absent' if offering is None else offering.schedule_text)
		last_offered = None
		if comparison.last_offered is not None:
			last_offered = f'{comparison.last_offered} - {_term_label(comparison.last_offered)}'
		values.extend([
			comparison.subject, comparison.target_section_count, last_offered, comparison.target_first_start,
		])
		for term in terms:
			offering = comparison.offerings.get(term)
			if offering is None:
				values.extend([None] * 5)
			else:
				values.extend([
					offering.delivery, offering.campus, offering.enrollment, offering.instructor, offering.when_where,
				])
		body.append(values)
	_write_table(sheet, headers, body, [16, 14, 28, 24, 25] + [27] * len(terms))
	for row_number, comparison in enumerate(rows, start=2):
		if comparison.availability in AVAILABILITY_COLORS:
			sheet.cell(row_number, 4).fill = openpyxl.styles.PatternFill(
				fill_type='solid', fgColor=AVAILABILITY_COLORS[comparison.availability],
			)
		if comparison.schedule_change not in PLAIN_SCHEDULE_STATES:
			sheet.cell(row_number, 5).fill = openpyxl.styles.PatternFill(fill_type='solid', fgColor='FFECCC')

	sheet.freeze_panes = 'D2'
	last_column = openpyxl.utils.get_column_letter(len(headers))
	first_detail = openpyxl.utils.get_column_letter(visible_count + 1)
	sheet.column_dimensions.group(first_detail, last_column, outline_level=1, hidden=True)
	sheet.column_dimensions[first_detail].width = 26
	sheet.column_dimensions[openpyxl.utils.get_column_letter(visible_count)].collapsed = True
	sheet.sheet_properties.outlinePr.summaryRight = False
	sheet.sheet_properties.outlinePr.showOutlineSymbols = True
	sheet.sheet_view.showOutlineSymbols = True


#============================================
def _write_overview(
	summary: openpyxl.worksheet.worksheet.Worksheet,
	offering_changes: openpyxl.worksheet.worksheet.Worksheet,
	previously_offered: openpyxl.worksheet.worksheet.Worksheet,
	terms: list[str],
	subjects: list[str],
	rows: list[course_scheduling.semester_comparison.SectionComparison],
) -> None:
	"""Build the subject totals and course-level review from the section union."""
	target = terms[-1]
	courses = collections.defaultdict(lambda: collections.defaultdict(dict))
	counts = {subject: collections.Counter() for subject in subjects}
	for row in rows:
		subject_counts = counts[row.subject]
		subject_counts[row.availability] += 1
		if target not in row.offerings:
			subject_counts['Historical sections not scheduled'] += 1
		if row.schedule_change not in PLAIN_SCHEDULE_STATES:
			subject_counts['Changed meeting schedules'] += 1
		for term, offering in row.offerings.items():
			subject_counts[f'{term} sections'] += 1
			courses[(row.subject, row.course_number)][term][row.section] = offering

	historical = []
	review = []
	for (subject, number), offerings in sorted(courses.items()):
		subject_counts = counts[subject]
		for term in offerings:
			subject_counts[f'{term} courses'] += 1
		latest = max(offerings)
		title = next(iter(offerings[latest].values())).title
		if target not in offerings:
			subject_counts['Previously offered courses'] += 1
			pairs = [course_scheduling.full_course_memory.parse_enrolled(section.enrollment)
				for section in offerings[latest].values()]
			enrolled = capacity = None
			if all(pair[0] is not None for pair in pairs):
				enrolled, capacity = map(sum, zip(*pairs))
			historical.append([subject, number, title, _term_label(latest),
				*(len(offerings.get(term, {})) for term in terms), enrolled, capacity])
			continue
		changes = course_scheduling.semester_comparison.course_changes(offerings)
		subject_counts['Courses with format changes'] += any(change.delivery for change in changes)
		for change in changes:
			review.append([subject, number, title, _term_label(change.before), _term_label(change.after),
				change.delivery, change.campus, change.campus_availability, change.sections])

	metrics = [(f'{term} {unit}', f'{_term_label(term)} {unit}')
		for term in terms for unit in ('courses', 'sections')]
	prior_term = _term_label(terms[-2]) if len(terms) > 1 else 'the prior term'
	metrics.extend([
		('Continuing', f'Draft sections also offered in {prior_term}'),
		('Returning', f'Draft sections back after skipping {prior_term}'),
		('Added', 'Draft sections with no prior offering in this comparison'),
		('Historical sections not scheduled', 'Previously offered sections absent from draft'),
		('Previously offered courses', 'Previously offered courses with zero draft sections'),
	])
	metrics.extend((metric, metric) for metric in (
		'Changed meeting schedules', 'Courses with format changes',
	))
	totals = [[label, *(counts[subject][key] for subject in subjects),
		sum(counts[subject][key] for subject in subjects)] for key, label in metrics]
	_write_table(summary, ['Metric', *subjects, 'Total'], totals, [56] + [12] * (len(subjects) + 1))
	centered = openpyxl.styles.Alignment(horizontal='center', vertical='top', wrap_text=True)
	for values in summary.iter_rows(min_col=2):
		for cell in values:
			cell.alignment = centered
	summary.freeze_panes = 'A2'
	_write_table(offering_changes, [
		'Subject', 'Course number', 'Title', 'From', 'To', 'Format', 'Campus', 'Campus availability', 'Section codes',
	], review, [12, 16, 30, 15, 15, 23, 16, 22, 29])
	offering_changes.freeze_panes = 'D2'
	_write_table(previously_offered,
		['Subject', 'Course number', 'Title', 'Last offered',
			*(_term_label(term) for term in terms), 'Last enrolled', 'Last capacity'],
		historical, [12, 16, 36, 16] + [15] * len(terms) + [16, 16])
	previously_offered.freeze_panes = 'D2'


#============================================
def write_comparison_workbook(
	output_path: pathlib.Path,
	terms: list[str],
	retrieved_at: dict[str, datetime.datetime],
	rows: list[course_scheduling.semester_comparison.SectionComparison],
	subjects: list[str],
) -> None:
	"""Write the subject tables and planning overviews, then atomically publish them."""
	workbook = openpyxl.Workbook()
	summary = workbook.active
	summary.title = 'Summary'
	offering_changes = workbook.create_sheet('Offering Changes')
	previously_offered = workbook.create_sheet('Previously Offered')
	_write_overview(summary, offering_changes, previously_offered, terms, subjects, rows)
	for subject in subjects:
		_write_subject(workbook.create_sheet(subject), terms, [row for row in rows if row.subject == subject])
	source = workbook.create_sheet('Source Data')
	_write_row(source, 1, ['Course Finder source', course_scheduling.banner_http.BASE_URL])
	source['B1'].hyperlink = course_scheduling.banner_http.BASE_URL
	source.row_dimensions[1].height = 32
	_write_row(source, 2, ['Planning term', _term_label(terms[-1])])
	_write_row(source, 3, ['Subjects', ', '.join(subjects)])
	_write_table(source, ['Banner term', 'Semester', 'Retrieved (UTC)'], [
		[term, _term_label(term), f'{retrieved_at[term].astimezone(datetime.UTC):%Y-%m-%d %H:%M:%S}']
		for term in terms
	], [22, 68, 26], header_row=5)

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
