"""Regression cases for title formatting in Banner course names."""

# local repo modules
import course_scheduling.course_title


#============================================
def test_roman_numeral_inside_a_hyphenated_word_stays_uppercase() -> None:
	"""Real Banner form "GENERAL CHEMISTRY II-LECT" keeps the numeral uppercase."""
	result = course_scheduling.course_title.smart_title_case("GENERAL CHEMISTRY II-LECT")
	assert result == "General Chemistry II-Lect"


#============================================
def test_minor_word_is_capitalized_at_the_start() -> None:
	"""The opening word is capitalized while interior articles stay lowercase."""
	result = course_scheduling.course_title.smart_title_case("THE SCIENCE OF THE MIND")
	assert result == "The Science of the Mind"


#============================================
def test_word_run_together_with_an_ampersand_capitalizes() -> None:
	"""Real Banner form "ANATOMY &PHYSIOLOGY I" capitalizes past the ampersand."""
	result = course_scheduling.course_title.smart_title_case("ANATOMY &PHYSIOLOGY I")
	assert result == "Anatomy &Physiology I"
