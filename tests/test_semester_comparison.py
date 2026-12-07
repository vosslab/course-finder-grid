"""Protect exact section identity, availability, and complete meeting comparisons."""

# Standard Library
import datetime

# PIP3 modules
import pytest

# local repo modules
import course_scheduling.html_tokens
import course_scheduling.semester_comparison


#============================================
def row(label: str, when: str = "M 9:00 AM - 10:00 AM / SCH 100") -> dict:
	"""Build a raw Banner row with the parser's numeric course field."""
	subject, code_section = label.split()
	code, section = code_section.split("-")
	return {
		"Label": label, "Subject": subject, "Course_Number": int(code.rstrip("H")),
		"Section": section, "Title": label, "Campus": "SCHAUMBURG CAMPUS",
		"Enrolled": "12 of 20", "Instructor": "A. Teacher", "When_Where": when,
	}


#============================================
def test_exact_identity_and_availability() -> None:
	"""Suffixes and exact section codes must survive the union and target count."""
	terms = {
		"202510": [row("BIOL 301-01"), row("BIOL 301-24B"), row("BIOL 301H-01"),
			row("BIOL 302-01"), row("BIOL 303-CODE")],
		"202610": [row("BIOL 301-01"), row("BIOL 301-24B")],
		"202710": [row("BIOL 301-01"), row("BIOL 301-02"), row("BIOL 303-CODE")],
	}
	result = {item.label: item for item in
		course_scheduling.semester_comparison.compare_sections("202710", terms)}
	assert {label: item.availability for label, item in result.items()} == {
		"BIOL 301-01": "Continuing", "BIOL 301-24B": "Missing section",
		"BIOL 301H-01": "Missing course", "BIOL 302-01": "Missing course",
		"BIOL 303-CODE": "Returning", "BIOL 301-02": "Added",
	}
	assert result["BIOL 301-24B"].target_section_count == 2
	assert result["BIOL 301H-01"].course_number == "301H"
	assert result["BIOL 303-CODE"].last_offered == "202510"
	assert result["BIOL 303-CODE"].schedule_change == "Unchanged"
	assert result["BIOL 302-01"].schedule_change == "Not applicable"


#============================================
@pytest.mark.parametrize("problem", ["duplicate", "section", "subject", "number", "ambiguous"])
def test_invalid_identity_has_term_and_subject(problem: str) -> None:
	"""Ambiguous identities must fail instead of silently joining unrelated sections."""
	bad = row("BIOL 301-01")
	rows = [bad]
	if problem == "duplicate":
		rows.append(dict(bad))
	elif problem == "ambiguous":
		bad["Label"] += " / BIOL 401-20"
	else:
		bad[{"section": "Section", "subject": "Subject", "number": "Course_Number"}[problem]] = "X"
	with pytest.raises(ValueError, match="Term 202710, subject"):
		course_scheduling.semester_comparison.compare_sections("202710", {"202710": rows})


#============================================
@pytest.mark.parametrize("old,new,expected", [
	("M 9:00 AM - 10:00 AM", "W 9:00 AM - 10:00 AM", "Days changed"),
	("M 9:00 AM - 10:00 AM", "M 10:00 AM - 11:00 AM", "Time changed"),
	("M 9:00 AM - 10:00 AM", "W 10:00 AM - 11:00 AM", "Days and times changed"),
	("M 9:00 AM - 10:00 AM", "M 9:00 AM - 10:00 AM W 1:00 PM - 2:00 PM", "Meeting added"),
	("M 9:00 AM - 10:00 AM W 1:00 PM - 2:00 PM", "M 9:00 AM - 10:00 AM", "Meeting removed"),
	("Online", "TBA", "Online/TBA transition"),
	("Online", "M 9:00 AM - 10:00 AM", "Online/TBA transition"),
	("TBA", "TBD", "Unchanged"),
	("Online M 9:00 AM - 10:00 AM", "Online M 10:00 AM - 11:00 AM", "Time changed"),
	("Unscheduled", "Unscheduled", "Review required"),
	("M 13:00 AM - 10:00 AM", "M 9:00 AM - 10:00 AM", "Review required"),
	("SA 9:00 AM - 10:00 AM", "SU 9:00 AM - 10:00 AM", "Days changed"),
	("M 9:00 AM - 10:00 AM W 1:00 PM - 2:00 PM",
		"M 9:00 AM - 10:00 AM W 2:00 PM - 3:00 PM", "Time changed"),
	("M 9:00 AM - 10:00 AM W 1:00 PM - 2:00 PM",
		"T 9:00 AM - 10:00 AM R 1:00 PM - 2:00 PM F 1:00 PM - 2:00 PM",
		"Meeting patterns changed (+1 meetings)"),
])
def test_schedule_changes(old: str, new: str, expected: str) -> None:
	"""Use complete meetings and keep unknown data visible for human review."""
	result = course_scheduling.semester_comparison.compare_sections("202710", {
		"202610": [row("BIOL 301-01", old)], "202710": [row("BIOL 301-01", new)],
	})[0]
	assert result.schedule_change == expected
	assert result.offerings["202710"].enrollment == "12 of 20"


#============================================
def test_room_calendar_order_and_first_start() -> None:
	"""Rooms, calendar dates, and block order do not change weekly timing."""
	old = "W 1:00 PM - 2:00 PM / SCH 100 M 9:00 AM - 10:00 AM / SCH 100 01/01-05/01"
	new = "M 9:00 AM - 10:00 AM / CH 200 W 1:00 PM - 2:00 PM / CH 200 01/10-05/10"
	result = course_scheduling.semester_comparison.compare_sections("202710", {
		"202610": [row("BIOL 301-01", old)], "202710": [row("BIOL 301-01", new)],
	})[0]
	assert result.schedule_change == "Unchanged"
	assert result.target_first_start == datetime.time(9)
	assert result.offerings["202710"].schedule_text == "M 9:00 AM-10:00 AM\nW 1:00 PM-2:00 PM"
	assert course_scheduling.html_tokens.parse_meeting_blocks("SU 9:00 AM - 10:00 AM")[0]["Days"] == ["S"]


#============================================
def test_duplicate_meetings_day_aliases_and_untimed_display() -> None:
	"""Meeting multiplicity matters while equivalent day spellings do not."""
	compare = course_scheduling.semester_comparison.compare_sections
	old = "T TH 9:00AM - 10:00AM"
	new = "R TU 9:00 AM - 10:00 AM"
	result = compare("202710", {
		"202610": [row("BIOL 301-01", old)], "202710": [row("BIOL 301-01", new)],
	})[0]
	assert result.schedule_change == "Unchanged"
	result = compare("202710", {
		"202610": [row("BIOL 301-01", new)],
		"202710": [row("BIOL 301-01", f"{new} {new}")],
	})[0]
	assert result.schedule_change == "Meeting added"
	result = compare("202710", {"202710": [row("BIOL 301-01", "Online TBA")]})[0]
	assert result.target_first_start is None
	assert result.offerings["202710"].schedule_text == "Online\nTBA"


#============================================
def test_unknown_partial_schedule_has_no_first_start() -> None:
	"""An unparsed second clock can be earlier than the valid meeting."""
	result = course_scheduling.semester_comparison.compare_sections("202710", {
		"202710": [row("BIOL 301-01", "M 9:00 AM - 10:00 AM W 13:00 PM - 2:00 PM")],
	})[0]
	assert result.target_first_start is None
	assert result.offerings["202710"].schedule_text.endswith("W 13:00 PM - 2:00 PM")
