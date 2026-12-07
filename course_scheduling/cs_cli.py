"""
Command-line interface for building a schedule grid from a CSV export.
"""

# Standard Library
import argparse

# local repo modules
import course_scheduling.course_filter
import course_scheduling.output_naming
import course_scheduling.csv_courses
import course_scheduling.grid_model
import course_scheduling.xlsx_writer


#============================================

def add_common_filters(parser: argparse.ArgumentParser) -> None:
	"""
	Add the shared course-filter flags to an argument parser.

	Covers campus, level, course-number series, subject, and lab-only filters.
	Every command that accepts these flags calls this function once so the
	flag definitions stay in a single place.

	Args:
		parser: The argparse ArgumentParser to augment.
	"""
	# Campus filters: append a campus constant to the campus list
	parser.add_argument(
		'-s', '--schaumburg', dest='campus', action='append_const',
		const='SCHAUMBURG CAMPUS', help='Filter for Schaumburg campus',
	)
	parser.add_argument(
		'-c', '--chicago', dest='campus', action='append_const',
		const='CHICAGO CAMPUS', help='Filter for Chicago campus',
	)
	# Level filters: U for undergraduate, G for graduate
	parser.add_argument(
		'-u', '--undergrad', '--undergraduate', dest='levels', action='append_const',
		const='U', help='Filter for undergraduate level classes',
	)
	parser.add_argument(
		'-g', '--grad', '--graduate', dest='levels', action='append_const',
		const='G', help='Filter for graduate level classes',
	)
	# Course number series filter (100, 200, 300, 400)
	parser.add_argument('-n', '--number', type=int, choices=[100, 200, 300, 400],
		action='append', help='Filter for specific course number series (100, 200, 300, 400)')
	# Subject flags: repeatable append_const per subject code
	parser.add_argument('--biol', dest='subjects', action='append_const', const='BIOL', help='Filter for BIOL subject')
	parser.add_argument('--chem', dest='subjects', action='append_const', const='CHEM', help='Filter for CHEM subject')
	parser.add_argument('--phys', dest='subjects', action='append_const', const='PHYS', help='Filter for PHYS subject')
	parser.add_argument('--bchm', dest='subjects', action='append_const', const='BCHM', help='Filter for BCHM subject')
	parser.add_argument('--math', dest='subjects', action='append_const', const='MATH', help='Filter for MATH subject')
	# Lab-only mode: keep only sections that look like lab meetings
	parser.add_argument('--lab-only', action='store_true', help='Filter for likely lab sections only')


#============================================

def filter_spec_from_args(args: argparse.Namespace) -> course_scheduling.course_filter.FilterSpec:
	"""
	Build a FilterSpec from parsed command-line arguments.

	This is the single argparse->FilterSpec boundary; every command that
	accepts filter flags calls this to convert the parsed Namespace into a
	FilterSpec that the library can consume without importing argparse.

	Args:
		args: Parsed argparse Namespace; must carry subjects, campus, levels,
			number, and lab_only attributes (as populated by add_common_filters).

	Returns:
		course_scheduling.course_filter.FilterSpec: Populated filter spec.
	"""
	filter_spec = course_scheduling.course_filter.FilterSpec(
		subjects=args.subjects,
		campus=args.campus,
		levels=args.levels,
		number=args.number,
		lab_only=args.lab_only,
	)
	return filter_spec


#============================================

def output_filename_from_args(args: argparse.Namespace) -> str:
	"""
	Derive an output filename from the active filter selections in parsed args.

	Args:
		args: Parsed argparse Namespace; must carry subjects, levels, number,
			and campus attributes (as populated by add_common_filters).

	Returns:
		str: Generated output filename.
	"""
	filename = course_scheduling.output_naming.generate_output_filename(
		args.subjects, args.levels, args.number, args.campus
	)
	return filename


#============================================

def parse_args() -> argparse.Namespace:
	"""Parse the CSV workbook input, output, and filter options."""
	parser = argparse.ArgumentParser(
		description='Build an Excel schedule grid from a draft-schedule CSV file.'
	)
	parser.add_argument(
		'-i', '-f', '--file', dest='input_file', required=True,
		help='Path to the CSV file with class data',
	)
	parser.add_argument(
		'-o', '--output', dest='output_file',
		help='Output path for the Excel grid file (derived from filters if omitted)',
	)
	add_common_filters(parser)
	return parser.parse_args()


#============================================

def main() -> None:
	"""Run the CSV-to-XLSX grid workflow."""
	args = parse_args()
	filter_spec = filter_spec_from_args(args)
	classes = course_scheduling.csv_courses.load_grid_rows(args.input_file, filter_spec)
	sorted_classes = sorted(classes, key=lambda row: row["Label"])
	schedule_grid = course_scheduling.grid_model.populate_schedule_grid(sorted_classes)
	output_file = args.output_file if args.output_file else output_filename_from_args(args)
	course_scheduling.xlsx_writer.create_spreadsheet(schedule_grid, sorted_classes, output_file)


if __name__ == '__main__':
	main()
