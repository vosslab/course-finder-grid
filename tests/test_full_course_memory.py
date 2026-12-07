"""Protect the persisted full-section history and capacity-change rules."""

# Standard Library
import pathlib

# local repo modules
import course_scheduling.full_course_memory


#============================================
def make_row(enrolled: int, capacity: int) -> dict:
	"""Build a synthetic snapshot row for the tracked section."""
	enrolled_text = f"{enrolled} / {capacity}"
	row = {
		"CRN": CRN_A,
		"Label": "BIOL 101-01",
		"Title": "Intro Biology",
		"Enrolled": enrolled_text,
	}
	return row


TERM = "202710"
CRN_A = "11111"


#============================================
def test_yaml_round_trip(tmp_path: pathlib.Path) -> None:
	"""save_memory then load_memory returns the same mapping."""
	memory_path = str(tmp_path / "memory.yaml")
	original = {
		TERM: {"22222": 30, "33333": 48},
		"202720": {"44444": 24},
	}
	course_scheduling.full_course_memory.save_memory(memory_path, original)
	loaded = course_scheduling.full_course_memory.load_memory(memory_path)
	assert loaded == original


#============================================
def test_capacity_bump_reports_and_records_new_capacity() -> None:
	"""A full section at higher capacity alerts once and updates its history."""
	memory = {TERM: {CRN_A: 30}}
	row = make_row(enrolled=36, capacity=36)
	events = course_scheduling.full_course_memory.detect_full_events([row], TERM, memory)
	assert [event["prev_capacity"] for event in events] == [30]
	course_scheduling.full_course_memory.record_full_events(memory, TERM, events)
	assert memory[TERM][CRN_A] == 36


#============================================
def test_below_remembered_capacity_fires_no_event() -> None:
	"""A full CRN at a capacity strictly below the remembered value produces zero events."""
	# remembered at 36; section now reports 30 capacity (drop in capacity)
	memory = {TERM: {CRN_A: 36}}
	row = make_row(enrolled=30, capacity=30)
	events = course_scheduling.full_course_memory.detect_full_events([row], TERM, memory)
	assert events == []


#============================================
def test_not_full_section_fires_no_event() -> None:
	"""A section with empty seats produces zero events regardless of memory."""
	row = make_row(enrolled=19, capacity=30)
	events = course_scheduling.full_course_memory.detect_full_events([row], TERM, memory={})
	assert events == []
