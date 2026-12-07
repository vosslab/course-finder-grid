"""
Term workbook coordinator: download -> parse -> grid -> write -> merge.

A thin coordinator for one term across one set of subjects. It downloads each
subject's HTML once, then for each grid configuration filters and expands the
parsed records into a schedule grid, writes the grid plus its analysis tables,
and merges populated tabs into a single workbook. The grid and rendering
logic itself lives in grid_model and xlsx_writer; this module only sequences
the calls. The default preset matrix of grid configurations lives here so the
command layer supplies only the term and subject list.
"""

# Standard Library
import os
import glob
import shutil
import datetime
import dataclasses
import tempfile

# local repo modules
import course_scheduling.term_code
import course_scheduling.xlsx_merge
import course_scheduling.grid_model
import course_scheduling.xlsx_writer
import course_scheduling.banner_http
import course_scheduling.html_courses
import course_scheduling.course_filter
import course_scheduling.parser_audit_tables
import course_scheduling.schedule_analysis_tables


#============================================

@dataclasses.dataclass
class GridConfig:
	"""
	One grid tab in the term workbook.

	Fields:
		output_file: Path for the grid xlsx, or None for a raw-table-only run.
		filter_spec: Filter state selecting which courses land on this grid.
		raw_table_output: Optional path for the raw parsed table.
		raw_table_only: When True, write only the raw table and skip the grid.
		lab_debug_csv: Optional path for the lab-filter debug rows.
		merge_analysis_tables: When True, this grid's common-hour and timeblock
			tables are merged into the final workbook.
	"""
	output_file: str | None
	filter_spec: course_scheduling.course_filter.FilterSpec
	raw_table_output: str | None = None
	raw_table_only: bool = False
	lab_debug_csv: str | None = None
	merge_analysis_tables: bool = False


#============================================

def analysis_paths(output_file: str) -> tuple[str, str]:
	"""
	Derive the common-hour and timeblock table paths from a grid output path.

	Args:
		output_file: Path to the grid xlsx (for example "foo-grid.xlsx").

	Returns:
		Tuple of (common_hour_path, timeblock_path).
	"""
	output_dir = os.path.dirname(output_file)
	base_name = os.path.basename(output_file)
	stem = base_name.replace("-grid.xlsx", "").replace(".xlsx", "")
	common_hour_path = os.path.join(output_dir, f"{stem}-common_hour.xlsx")
	timeblock_path = os.path.join(output_dir, f"{stem}-timeblock.xlsx")
	return common_hour_path, timeblock_path


#============================================

def default_grid_configs(term_code: str, subjects: list, output_dir: str,
		crns: frozenset[str] | None = None) -> list:
	"""
	Build the preset matrix of grid configurations for a term.

	Reproduces the standard set of department grids: lower undergrad, full
	undergrad, 300-level, graduate, Schaumburg, the two lab grids, the raw
	parsed table, and an all-courses grid whose analysis tables are merged.

	Args:
		term_code: Banner term code.
		subjects: Subject codes to include on every grid.
		output_dir: Directory for the grid and table outputs.
		crns: Optional CRNs selecting sections for every grid.

	Returns:
		List of GridConfig entries in merge order.
	"""
	subject_list = list(subjects)
	lab_debug_path = os.path.join(output_dir, f"lab_courses_{term_code}_debug.csv")
	raw_table_path = os.path.join(output_dir, f"raw_table_{term_code}-grid.xlsx")

	def spec(campus: list | None = None, levels: list | None = None,
			number: list | None = None, lab_only: bool = False) -> course_scheduling.course_filter.FilterSpec:
		# Build a FilterSpec with this run's subjects and the given filters.
		return course_scheduling.course_filter.FilterSpec(
			subjects=subject_list, campus=campus, levels=levels,
			number=number, lab_only=lab_only, crns=crns,
		)

	def grid_path(basename: str) -> str:
		return os.path.join(output_dir, basename)

	configs = [
		GridConfig(grid_path(f"lower_undergrad_{term_code}-grid.xlsx"),
			spec(campus=["CHICAGO CAMPUS"], number=[100, 200])),
		GridConfig(grid_path(f"undergrad_level_{term_code}-grid.xlsx"),
			spec(campus=["CHICAGO CAMPUS"], levels=["U"], number=[100, 200, 300])),
		GridConfig(grid_path(f"300_level_undergrad_{term_code}-grid.xlsx"),
			spec(levels=["U"], number=[300])),
		GridConfig(grid_path(f"graduate_level_{term_code}-grid.xlsx"),
			spec(levels=["G"])),
		GridConfig(grid_path(f"schaumburg_{term_code}-grid.xlsx"),
			spec(campus=["SCHAUMBURG CAMPUS"])),
		GridConfig(grid_path(f"lab_chicago_{term_code}-grid.xlsx"),
			spec(campus=["CHICAGO CAMPUS"], lab_only=True), lab_debug_csv=lab_debug_path),
		GridConfig(grid_path(f"lab_schaumburg_{term_code}-grid.xlsx"),
			spec(campus=["SCHAUMBURG CAMPUS"], lab_only=True)),
		GridConfig(None, spec(), raw_table_output=raw_table_path, raw_table_only=True),
		GridConfig(grid_path(f"all_courses_in_dept_{term_code}-grid.xlsx"),
			spec(), merge_analysis_tables=True),
	]
	return configs


#============================================

def clean_old_files(output_dir: str, term_code: str, merged_path: str,
		label_path: str, lab_debug_path: str) -> None:
	"""
	Remove old grid xlsx files and other intermediates before a fresh build.

	Args:
		output_dir: Directory containing the files.
		term_code: Banner term code.
		merged_path: Path to the merged output file.
		label_path: Path to the label-named copy.
		lab_debug_path: Path to the lab debug CSV.
	"""
	# Remove old grid files and stale analysis tables from a prior crashed run
	old_intermediates = []
	for pattern in ("*-grid.xlsx", "*-common_hour.xlsx", "*-timeblock.xlsx"):
		old_intermediates.extend(glob.glob(os.path.join(output_dir, pattern)))
	for path in old_intermediates:
		os.remove(path)
	# Remove specific old outputs
	for path in [
		os.path.join(output_dir, "all_class_schedule_grid_tabs.xlsx"),
		os.path.join(output_dir, f"all_class_schedule_{term_code}_grid_tabs.xlsx"),
		merged_path,
		label_path,
		lab_debug_path,
	]:
		if os.path.isfile(path):
			os.remove(path)


#============================================

def download_html_files(output_dir: str, term_code: str, subjects: list) -> list:
	"""
	Download course HTML for each subject into output_dir.

	Args:
		output_dir: Directory to write the downloaded HTML files.
		term_code: Banner term code.
		subjects: Subject codes to download.

	Returns:
		List of downloaded HTML file paths.
	"""
	html_files = []
	for subject in subjects:
		output_html = os.path.join(output_dir, f"course_finder_{term_code}_{subject}.html")
		course_scheduling.banner_http.download_subject(term_code, subject, output_html)
		html_files.append(output_html)
	return html_files


#============================================

def build_single_grid(html_files: list, config: GridConfig) -> str | None:
	"""
	Build one grid (and its tables) from the parsed HTML for one configuration.

	Mirrors the per-grid sequence: filter and expand into grid rows, optionally
	write the raw and lab-debug audit tables, and (unless raw-table-only) build
	the schedule grid, render the spreadsheet, and write the analysis tables.

	Args:
		html_files: Saved HTML file paths to parse.
		config: The grid configuration to build.

	Returns:
		Path to the worksheet to merge, or None when it has no course data.
	"""
	classes, raw_rows, lab_debug_rows, merged_courses = course_scheduling.html_courses.load_grid_rows(
		html_files, config.filter_spec
	)

	if config.raw_table_output and raw_rows:
		course_scheduling.parser_audit_tables.write_raw_table(raw_rows, config.raw_table_output)

	if config.lab_debug_csv:
		course_scheduling.parser_audit_tables.write_lab_debug_rows(lab_debug_rows, config.lab_debug_csv)

	if config.raw_table_only:
		return config.raw_table_output if raw_rows else None

	grid_file = None
	if classes:
		sorted_classes = sorted(classes, key=lambda row: row["Label"])
		schedule_grid = course_scheduling.grid_model.populate_schedule_grid(sorted_classes)
		course_scheduling.xlsx_writer.create_spreadsheet(schedule_grid, sorted_classes, config.output_file)
		grid_file = config.output_file

	# Write the analysis tables only for the merged (unfiltered) config, so the
	# single common-hour/timeblock pair is computed once from the full course set
	# instead of once per preset filter.
	if config.merge_analysis_tables:
		common_hour_path, timeblock_path = analysis_paths(config.output_file)
		course_scheduling.schedule_analysis_tables.write_common_hour_table(merged_courses, common_hour_path)
		course_scheduling.schedule_analysis_tables.write_timeblock_table(merged_courses, timeblock_path)
	return grid_file


#============================================

def merge_and_finalize(output_dir: str, grid_files: list, merged_path: str,
		label_path: str, term_code: str) -> None:
	"""
	Merge grid files, create the label copy, and clean up intermediates.

	Args:
		output_dir: Directory containing the merge inputs and side-effect files.
		grid_files: Grid xlsx paths in merge order.
		merged_path: Path for the merged output.
		label_path: Path for the label-named copy.
		term_code: Banner term code.
	"""
	if grid_files:
		course_scheduling.xlsx_merge.merge_workbooks(grid_files, merged_path)
	else:
		# A report with course removals can still need an attachment after the last section is gone.
		course_scheduling.parser_audit_tables.write_rows_to_xlsx(
			[], ["No courses matched the report filters."], merged_path, "No courses"
		)

	# Create label-named copy if different
	term_label = course_scheduling.term_code.term_code_to_label(term_code)
	if term_label != term_code:
		shutil.copy2(merged_path, label_path)
		print(f"Merged workbook: {merged_path}")
		print(f"Semester-label copy: {label_path}")
	else:
		print(f"Merged workbook: {merged_path}")

	# The standalone analysis tables are kept outside the merge list.
	for grid_file in grid_files:
		if os.path.isfile(grid_file):
			os.remove(grid_file)

	# Clean up downloaded HTML files
	html_pattern = os.path.join(output_dir, f"course_finder_{term_code}_*.html")
	for html_file in glob.glob(html_pattern):
		os.remove(html_file)


#============================================

def build_term_workbook_from_html_files(term_code: str, html_files: list,
		grid_configs: list, output_dir: str) -> str:
	"""
	Build the merged schedule-grid workbook from already-downloaded HTML.

	Builds populated grids from grid_configs, merges them into a single tabbed
	workbook, writes a semester-label copy, and cleans up the intermediate
	files. The email report uses this seam so its attachment comes from the
	same successful downloads that were diffed.

	Args:
		term_code: Banner term code.
		html_files: Saved Course Finder HTML paths to parse.
		grid_configs: List of GridConfig entries (the grid matrix) in merge order.
		output_dir: Directory for generated workbook outputs.

	Returns:
		Path to the finished workbook (the label copy when one was written,
		otherwise the term-code merged path).
	"""
	# Ensure the output directory exists before writing any grids.
	os.makedirs(output_dir, exist_ok=True)
	run_date = datetime.date.today().strftime("%Y_%m_%d")
	term_label = course_scheduling.term_code.term_code_to_label(term_code)
	merged_path = os.path.join(output_dir, f"{term_code}_schedule_grid-{run_date}.xlsx")
	label_path = os.path.join(output_dir, f"{term_label}_schedule_grid-{run_date}.xlsx")
	lab_debug_path = os.path.join(output_dir, f"lab_courses_{term_code}_debug.csv")

	# Clean old outputs before generating a fresh set.
	clean_old_files(output_dir, term_code, merged_path, label_path, lab_debug_path)

	# Build each grid and assemble the merge list in configuration order.
	# The common-hour and timeblock analysis tables are written by
	# build_single_grid as standalone deliverables; they are intentionally
	# left out of grid_files so they stay separate files and do not become
	# workbook tabs (and so merge_and_finalize cleanup does not delete them).
	grid_files = []
	for config in grid_configs:
		grid_file = build_single_grid(html_files, config)
		if grid_file is not None:
			grid_files.append(grid_file)

	# Emit the lab-debug note before the workbook summary so the final stdout
	# line stays the merged workbook path (printed by the caller).
	print(f"Lab debug CSV: {lab_debug_path}")
	merge_and_finalize(output_dir, grid_files, merged_path, label_path, term_code)

	# Prefer the semester-label copy when one was written.
	xlsx_path = label_path if os.path.isfile(label_path) else merged_path
	return xlsx_path


#============================================

def build_report_workbook_from_html_files(report_name: str, term_code: str,
		html_files: list, subjects: list, output_dir: str,
		crns: frozenset[str] | None = None) -> str:
	"""
	Build one configured report workbook without sharing its intermediate files.

	Args:
		report_name: Validated configured report name.
		term_code: Banner term code.
		html_files: Successful report downloads.
		subjects: Subject codes represented in the downloads.
		output_dir: Root output directory for the Mail attachment.
		crns: Optional CRNs selecting sections for this report.

	Returns:
		Absolute attachment path directly below output_dir.
	"""
	os.makedirs(output_dir, exist_ok=True)
	work_dir = tempfile.mkdtemp(prefix=f"{report_name}_{term_code}_", dir=output_dir)
	try:
		grid_configs = default_grid_configs(term_code, subjects, work_dir, crns)
		workbook_path = build_term_workbook_from_html_files(
			term_code, html_files, grid_configs, work_dir
		)
		term_label = course_scheduling.term_code.term_code_to_label(term_code)
		run_date = datetime.date.today().strftime("%Y_%m_%d")
		attachment_name = f"{report_name}_{term_label}_schedule_grid-{run_date}.xlsx"
		attachment_path = os.path.join(output_dir, attachment_name)
		shutil.move(workbook_path, attachment_path)
		return attachment_path
	finally:
		shutil.rmtree(work_dir, ignore_errors=True)


#============================================

def build_term_workbook(term_code: str, subjects: list,
		grid_configs: list, output_dir: str) -> str:
	"""
	Download one subject set and build its merged schedule-grid workbook.

	Args:
		term_code: Banner term code.
		subjects: Subject codes to download once and grid across.
		grid_configs: List of GridConfig entries in merge order.
		output_dir: Directory for the downloads and generated workbook.

	Returns:
		Path to the finished workbook.
	"""
	os.makedirs(output_dir, exist_ok=True)
	html_files = download_html_files(output_dir, term_code, subjects)
	xlsx_path = build_term_workbook_from_html_files(
		term_code, html_files, grid_configs, output_dir
	)
	return xlsx_path
