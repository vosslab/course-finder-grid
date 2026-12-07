"""Exercise two configured reports that watch the same Banner subject."""

# Standard Library
import pathlib

# PIP3 modules
import pytest

# local repo modules
import course_scheduling.banner_http
import course_scheduling.csv_cache
import course_scheduling.email_sender
import course_scheduling.html_courses
import course_scheduling.report_pipeline
import course_scheduling.workbook_builder


#============================================

def test_overlapping_reports_keep_separate_baselines_and_attachments(
		monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
	"""Both reports notice the same change and only the selected sections are attached."""
	cache = tmp_path / "cache"
	monkeypatch.setattr(course_scheduling.csv_cache, "CACHE_DIR", str(cache))
	monkeypatch.setattr(course_scheduling.report_pipeline, "REPO_ROOT", str(tmp_path))
	messages = []
	instructor = "Smith"

	def download(_term: str, _subject: str, output_path: str) -> None:
		"""Return the same synthetic sections to each report."""
		html = ""
		for section, crn in (("01", "11111"), ("02", "22222")):
			html += (
				'\n<div class="courseResultsBox">\n'
				'  <div><div class="dataLabel">Class</div>'
				f'<div class="dataValue">MATH 121-{section}</div></div>\n'
				'  <div><div class="dataLabel">Title</div><div class="dataValue">Calculus</div></div>\n'
				f'  <div><div class="dataLabel">CRN</div><div class="dataValue">{crn}</div></div>\n'
				'  <div><div class="dataLabel">When / Where</div>'
				'<div class="dataValue">M 9:00 AM - 10:00 AM</div></div>\n'
				'  <div><div class="dataLabel">Instructor</div>'
				f'<div class="dataValue">{instructor}</div></div>\n'
				'  <div><div class="dataLabel">Enrolled</div><div class="dataValue">10 / 20</div></div>\n'
				'</div>\n'
			)
		pathlib.Path(output_path).write_text(html, encoding="utf-8")

	def build(_term: str, html: list, configs: list, work_dir: str) -> str:
		"""Check the rows handed to the raw-data sheet without rendering every sheet."""
		config = next(grid for grid in configs if grid.raw_table_only)
		assert all(grid.filter_spec.crns == config.filter_spec.crns for grid in configs)
		_, rows, _, _ = course_scheduling.html_courses.load_grid_rows(html, config.filter_spec)
		path = pathlib.Path(work_dir) / "workbook.xlsx"
		path.write_text("\n".join(row["CRN"] for row in rows), encoding="utf-8")
		return str(path)

	def send(recipients: tuple[str, ...], subject: str, _body: str, attachment: str) -> None:
		"""Record the attachment and its selected sections without sending real mail."""
		path = pathlib.Path(attachment)
		crns = set(path.read_text(encoding="utf-8").splitlines())
		messages.append((recipients, subject, path, crns))

	monkeypatch.setattr(course_scheduling.banner_http, "download_subject", download)
	monkeypatch.setattr(course_scheduling.email_sender, "send_email", send)
	monkeypatch.setattr(course_scheduling.workbook_builder, "build_term_workbook_from_html_files", build)
	math_recipient, section_recipient = course_scheduling.email_sender.RECIPIENTS
	reports = [
		("math", (math_recipient,), None),
		("section", (section_recipient,), frozenset({"11111"})),
	]
	run_report = course_scheduling.report_pipeline.run_report
	run_report("202810", ["MATH"], True, report_name="math")
	assert not cache.exists()

	for name, recipients, crns in reports:
		run_report("202810", ["MATH"], False, report_name=name, recipients=recipients, crns=crns)
	assert messages == []

	instructor = "Patel"
	for name, recipients, crns in reports:
		run_report("202810", ["MATH"], False, report_name=name, recipients=recipients, crns=crns)
	assert [message[0] for message in messages] == [(math_recipient,), (section_recipient,)]
	assert [message[3] for message in messages] == [{"11111", "22222"}, {"11111"}]
	for (name, _, _), (_, subject, path, _) in zip(reports, messages, strict=True):
		assert f"{name.title()}, Fall 2027" in subject
		assert path.parent == tmp_path / "output"
		assert path.name.startswith(f"{name}_Fall_2027_")
