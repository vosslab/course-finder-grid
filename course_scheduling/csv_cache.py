"""
CSV cache persistence for the schedule change-detection workflow.

Owns the on-disk cache directory: where the per-subject snapshot CSVs and
the durable full-section memory file live, when the cache was last refreshed,
and copying freshly parsed CSVs into the cache after a successful run.
"""

# Standard Library
import os
import shutil
import logging
import datetime

# Directory layout: the package holds code only; runtime cache state lives at
# the repo root under cache/ so course_scheduling/ stays code-only.
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(PACKAGE_DIR)
CACHE_DIR = os.path.join(REPO_ROOT, "cache")
# Durable per-term "now full" memory file (see full_course_memory).
FULL_MEMORY_PATH = os.path.join(CACHE_DIR, "full_course_memory.yaml")


#============================================

def report_cache_dir(report_name: str) -> str:
	"""
	Return the isolated cache directory for one configured report.

	Args:
		report_name: Safe report identifier from the validated YAML configuration.

	Returns:
		Absolute report-specific cache directory.
	"""
	if not report_name or not report_name.replace("_", "").replace("-", "").isalnum():
		raise ValueError("Report names may contain only letters, numbers, hyphens, and underscores.")
	path = os.path.join(CACHE_DIR, "reports", report_name)
	return path


#============================================

def full_memory_path(cache_dir: str | None = None) -> str:
	"""
	Return the durable full-section memory path for a cache directory.

	Args:
		cache_dir: Cache directory, or None for the legacy shared cache.

	Returns:
		Absolute path to the full-section memory YAML file.
	"""
	base_dir = cache_dir if cache_dir is not None else CACHE_DIR
	path = os.path.join(base_dir, "full_course_memory.yaml")
	return path


#============================================

def ensure_cache_dir(cache_dir: str | None = None) -> None:
	"""
	Create the cache directory if it does not already exist.
	"""
	base_dir = cache_dir if cache_dir is not None else CACHE_DIR
	os.makedirs(base_dir, exist_ok=True)


#============================================

def cache_path(subject: str, term_code: str, cache_dir: str | None = None) -> str:
	"""
	Build the cached snapshot CSV path for one subject and term.

	Args:
		subject: Subject code like BIOL.
		term_code: Banner term code.
		cache_dir: Cache directory, or None for the legacy shared cache.

	Returns:
		Absolute path to the cached CSV for this subject and term.
	"""
	base_dir = cache_dir if cache_dir is not None else CACHE_DIR
	path = os.path.join(base_dir, f"{subject}_{term_code}.csv")
	return path


#============================================

def get_last_run_date(term_code: str, subjects: list,
		cache_dir: str | None = None) -> datetime.date | None:
	"""
	Determine the date of the last successful run from CSV cache mtimes.

	Args:
		term_code: Banner term code.
		subjects: Subject codes whose cache files mark a successful run.
		cache_dir: Cache directory, or None for the legacy shared cache.

	Returns:
		Date of the most recently modified cache file, or None if no cache exists.
	"""
	base_dir = cache_dir if cache_dir is not None else CACHE_DIR
	if not os.path.isdir(base_dir):
		return None
	# Find the newest mtime among cached CSVs for this term
	latest_mtime = None
	for subject in subjects:
		path = cache_path(subject, term_code, base_dir)
		if os.path.isfile(path):
			mtime = os.path.getmtime(path)
			if latest_mtime is None or mtime > latest_mtime:
				latest_mtime = mtime
	if latest_mtime is None:
		return None
	last_date = datetime.date.fromtimestamp(latest_mtime)
	return last_date


#============================================

def update_csv_cache(term_code: str, tmp_dir: str, changed_subjects: list,
		cache_dir: str | None = None) -> None:
	"""
	Copy new CSVs into the cache directory for changed subjects.

	Args:
		term_code: Banner term code.
		tmp_dir: Temporary directory holding the freshly parsed CSV files.
		changed_subjects: Subject codes whose cache should be refreshed.
		cache_dir: Cache directory, or None for the legacy shared cache.
	"""
	base_dir = cache_dir if cache_dir is not None else CACHE_DIR
	ensure_cache_dir(base_dir)
	for subject in changed_subjects:
		src = os.path.join(tmp_dir, f"{subject}_{term_code}.csv")
		dst = cache_path(subject, term_code, base_dir)
		shutil.copy2(src, dst)
		logging.info("Updated cache: %s", os.path.basename(dst))
