"""Compare exact Banner section identities and complete meeting patterns across terms."""

# Standard Library
import collections
import dataclasses
import datetime
import itertools
import re

# local repo modules
import course_scheduling.course_label
import course_scheduling.html_tokens

COURSE_NOT_SCHEDULED = "Course not scheduled"
SECTION_NOT_SCHEDULED = "Section not scheduled"
BANNER_FORMATS = {
	"face to face": "Face to Face", "hybrid course": "Hybrid", "online": "Online", "remote": "Remote",
}


@dataclasses.dataclass
class SectionOffering:
	"""The source fields and readable schedule for one offered section."""

	title: str
	campus: str | None
	enrollment: str
	instructor: str
	when_where: str
	schedule_text: str
	delivery: str | None = None


@dataclasses.dataclass
class SectionComparison:
	"""An exact section's availability and schedule comparison."""

	label: str
	subject: str
	course_number: str
	section: str
	title: str
	availability: str
	schedule_change: str
	target_section_count: int
	last_offered: str | None
	target_first_start: datetime.time | None
	offerings: dict[str, SectionOffering]


@dataclasses.dataclass
class CourseChange:
	"""A change within a course or at one campus across two offerings."""

	before: str
	after: str
	delivery: str | None
	campus: str | None
	campus_availability: str | None
	sections: str | None


#============================================
def instructional_format(attributes: str, when_where: str) -> str | None:
	"""Use Banner's format attributes, falling back to explicit online or Zoom text."""
	formats = {
		BANNER_FORMATS[token] for token in attributes.casefold().split(" and ")
		if token in BANNER_FORMATS
	}
	if formats:
		return " / ".join(sorted(formats))
	if re.search(r"\bONLINE\b", when_where, re.IGNORECASE):
		return "Online"
	if re.search(r"/\s*ZOOM\b", when_where, re.IGNORECASE):
		return "Remote"
	return None


#============================================
def sections_by_campus(offerings: dict[str, SectionOffering]) -> dict[str | None, dict[str, SectionOffering]]:
	"""Group by confirmed campus, with remote and unresolved sections under None."""
	groups = collections.defaultdict(dict)
	for code, offering in offerings.items():
		location = offering.when_where.upper()
		campuses = []
		if re.search(r"\bSCHAUMBURG\b|/\s*SCH\b", location):
			campuses.append("Schaumburg")
		if re.search(r"\bCHICAGO\b|/\s*(?:WB|AUD)\b", location):
			campuses.append("Chicago")
		for campus in campuses or [None]:
			groups[campus][code] = offering
	return groups


#============================================
def section_codes(offerings: dict[str, SectionOffering]) -> str:
	"""Show the count and exact section codes for one offering."""
	if not offerings:
		return '0'
	return f"{len(offerings)} ({', '.join(sorted(offerings))})"


#============================================
def course_changes(offerings: dict[str, dict[str, SectionOffering]]) -> list[CourseChange]:
	"""Report campus availability and compare like offerings for format and section changes."""
	changes = []
	for before, after in itertools.pairwise(sorted(offerings)):
		old_groups = sections_by_campus(offerings[before])
		new_groups = sections_by_campus(offerings[after])
		campuses = old_groups.keys() ^ new_groups.keys()
		for campus in sorted(campuses - {None}):
			old = old_groups.get(campus, {})
			new = new_groups.get(campus, {})
			absent_groups = new_groups if old else old_groups
			if any(item.delivery not in ('Online', 'Remote') for item in absent_groups.get(None, {}).values()):
				continue
			status = COURSE_NOT_SCHEDULED if old else 'Added'
			sections = f"{section_codes(old)} -> {section_codes(new)}"
			changes.append(CourseChange(before, after, None, campus, status, sections))

		shared = sorted(old_groups.keys() & new_groups.keys(), key=lambda campus: campus or '')
		pairs = [(campus, old_groups[campus], new_groups[campus]) for campus in shared]
		# A single-campus course can also switch to or from an unlocated delivery format.
		if not shared and len(old_groups) == len(new_groups) == 1 and None in (old_groups.keys() | new_groups.keys()):
			pairs.append((None, offerings[before], offerings[after]))
		for campus, old, new in pairs:
			old_formats = {item.delivery for item in old.values()}
			new_formats = {item.delivery for item in new.values()}
			delivery = None
			if None not in old_formats | new_formats and old_formats != new_formats:
				delivery = f"{', '.join(sorted(old_formats))} -> {', '.join(sorted(new_formats))}"
			sections = None
			if shared and old.keys() != new.keys():
				sections = f"{section_codes(old)} -> {section_codes(new)}"
			if delivery or sections:
				changes.append(CourseChange(before, after, delivery, campus, None, sections))
	return changes


#============================================
def section_identity(row: dict, term: str) -> tuple[str, str, str, str]:
	"""Validate raw parser fields against the authoritative full section label."""
	label = course_scheduling.course_label.normalize_label_key(row["Label"])
	subject = str(row["Subject"]).strip()
	context = f"Term {term}, subject {subject}"
	match = re.fullmatch(course_scheduling.course_label.LABEL_PATTERN, label)
	if match is None:
		raise ValueError(f"{context}: ambiguous section identity {label!r}")
	parsed_subject, number, suffix, section = match.groups()
	course_number = number + suffix
	parsed = course_scheduling.course_label.normalize_course_label(label)
	if (subject != parsed_subject or str(row["Section"]).strip() != section
		or str(row["Course_Number"]).strip() not in (str(parsed[1]), course_number)):
		raise ValueError(f"{context}: fields disagree with section label {label!r}")
	return label, subject, course_number, section


#============================================
def schedule_pattern(when_where: str) -> tuple[collections.Counter, str, str]:
	"""Normalize all meeting blocks while preserving untimed and unknown schedules."""
	cleaned = course_scheduling.html_tokens.normalize_label_text(when_where)
	blocks = course_scheduling.html_tokens.parse_meeting_blocks(cleaned, distinct_sunday=True)
	pattern = collections.Counter()
	texts = []
	for block in blocks:
		days = tuple(day for day in "MTWRFSU" if day in block["Days"])
		pattern[(days, block["Start"], block["End"])] += 1
		start = block["Start"].strftime("%I:%M %p").lstrip("0")
		end = block["End"].strftime("%I:%M %p").lstrip("0")
		texts.append(f"{''.join(days)} {start}-{end}")
	# A failed clock or unrecognized extra clock must not look like a valid partial schedule.
	clock_count = len(re.findall(r"\d{1,2}:\d{2}", cleaned))
	if clock_count != 2 * len(blocks):
		return pattern, "unknown", cleaned
	if re.search(r"\bONLINE\b", cleaned, re.IGNORECASE):
		pattern[("Online",)] += 1
		texts.append("Online")
	if re.search(r"\b(?:TBA|TBD)\b", cleaned, re.IGNORECASE):
		pattern[("TBA",)] += 1
		texts.append("TBA")
	if not pattern:
		return pattern, "unknown", cleaned
	status = "timed" if blocks else "untimed"
	return pattern, status, "\n".join(texts)


#============================================
def describe_schedule_change(old: tuple, new: tuple) -> str:
	"""Describe remaining meeting changes after exact shared blocks cancel."""
	old_pattern, old_status, unused_old_text = old
	new_pattern, new_status, unused_new_text = new
	if "unknown" in (old_status, new_status):
		return "Review required"
	if old_pattern == new_pattern:
		return "Unchanged"
	old_untimed = collections.Counter({key: count for key, count in old_pattern.items() if len(key) == 1})
	new_untimed = collections.Counter({key: count for key, count in new_pattern.items() if len(key) == 1})
	if old_untimed != new_untimed:
		return "Online/TBA transition"
	removed = list((old_pattern - new_pattern).elements())
	added = list((new_pattern - old_pattern).elements())
	if not removed:
		return "Meeting added"
	if not added:
		return "Meeting removed"
	if len(removed) == len(added) == 1:
		if removed[0][0] == added[0][0]:
			return "Time changed"
		if removed[0][1:] == added[0][1:]:
			return "Days changed"
		return "Days and times changed"
	change = "Meeting patterns changed"
	if len(added) != len(removed):
		change += f" ({len(added) - len(removed):+d} meetings)"
	return change


#============================================
def compare_sections(target_term: str, term_rows: dict[str, list[dict]]) -> list[SectionComparison]:
	"""Join exact section labels and compare target to each section's last prior offering."""
	if target_term not in term_rows:
		raise ValueError(f"Target term {target_term!r} is missing")
	if any(re.fullmatch(r"\d{6}", term) is None for term in term_rows):
		raise ValueError("Comparison terms must be six-digit Banner term codes")
	if any(term > target_term for term in term_rows):
		raise ValueError("Comparison history must precede the target term")
	terms = sorted(term_rows)
	history = [term for term in terms if term < target_term]
	identities = {}
	offerings = collections.defaultdict(dict)
	patterns = {}
	course_counts = collections.Counter()
	for term in terms:
		for row in term_rows[term]:
			label, subject, course_number, section = section_identity(row, term)
			if term in offerings[label]:
				raise ValueError(f"Term {term}, subject {subject}: duplicate section {label!r}")
			identities[label] = (subject, course_number, section)
			pattern = schedule_pattern(row["When_Where"])
			patterns[(term, label)] = pattern
			offerings[label][term] = SectionOffering(
				row["Title"], row["Campus"], row["Enrolled"], row["Instructor"],
				row["When_Where"], pattern[2], instructional_format(row.get("Attributes", ""), row["When_Where"]),
			)
			if term == target_term:
				course_counts[(subject, course_number)] += 1
	comparisons = []
	for label in sorted(offerings):
		subject, course_number, section = identities[label]
		section_offerings = offerings[label]
		prior = [term for term in history if term in section_offerings]
		last_offered = prior[-1] if prior else None
		count = course_counts[(subject, course_number)]
		if target_term not in section_offerings:
			availability = SECTION_NOT_SCHEDULED if count else COURSE_NOT_SCHEDULED
		elif not prior:
			availability = "Added"
		elif history[-1] not in section_offerings:
			availability = "Returning"
		else:
			availability = "Continuing"
		change = "Not applicable"
		first_start = None
		if target_term in section_offerings:
			target_pattern = patterns[(target_term, label)]
			starts = [block[1] for block in target_pattern[0] if len(block) == 3]
			if target_pattern[1] != "unknown" and starts:
				first_start = min(starts)
			if last_offered is not None:
				change = describe_schedule_change(patterns[(last_offered, label)], target_pattern)
		latest = max(section_offerings)
		comparisons.append(SectionComparison(
			label, subject, course_number, section, section_offerings[latest].title,
			availability, change, count, last_offered, first_start, dict(section_offerings),
		))
	return comparisons
