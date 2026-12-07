"""
Sleep-loop scheduler for recurring schedule report runs.

Owns only the question of when to run again: it computes the next scheduled
slot, sleeps until then, and invokes a caller-supplied callback in-process. The
loop entry supplies a callback that starts short-lived report subprocesses for
each scheduled slot, keeping the long-lived scheduler free of the report pipeline.

Default schedule:
  Mon-Thu: 8:03am
  Fri:     8:03am and 6:07pm
  Sat-Sun: skip (sleeps until Monday 8:03am)
"""

# Standard Library
import time
import datetime
import collections.abc

# Schedule: list of (weekday, hour, minute) tuples.
# weekday uses Monday=0 .. Sunday=6 (matching datetime.weekday()).
SCHEDULE = []
# Mon-Fri at 8:03am
for _dow in range(5):
	SCHEDULE.append((_dow, 8, 3))
# Friday at 6:07pm
SCHEDULE.append((4, 18, 7))


#============================================

def next_run_time(now: datetime.datetime,
		schedule: collections.abc.Iterable[tuple[int, int, int]] = SCHEDULE,
		) -> datetime.datetime:
	"""
	Calculate the next scheduled run time from now.

	Args:
		now: Current datetime.

	Returns:
		Datetime of the next scheduled slot.
	"""
	slots = sorted(schedule)
	if not slots:
		raise ValueError("Schedule must contain at least one slot.")
	# Search a complete week, including the remainder of today.
	for days_ahead in range(8):
		future_date = now.date() + datetime.timedelta(days=days_ahead)
		for dow, hour, minute in slots:
			if dow == future_date.weekday():
				candidate = datetime.datetime.combine(future_date, datetime.time(hour, minute))
				if candidate > now:
					return candidate

	# Should never reach here with a weekly schedule
	raise RuntimeError("No scheduled slots found within 7 days")


#============================================

def format_duration(seconds: int) -> str:
	"""
	Format a duration in seconds as a human-readable string.

	Args:
		seconds: Number of seconds.

	Returns:
		String like '2h 15m' or '45m'.
	"""
	hours = seconds // 3600
	mins = (seconds % 3600) // 60
	if hours > 0:
		return f"{hours}h {mins}m"
	return f"{mins}m"


#============================================

def run_loop(callback: collections.abc.Callable[[datetime.datetime], None],
		schedule: collections.abc.Iterable[tuple[int, int, int]] = SCHEDULE,
		) -> None:
	"""
	Sleep until the next scheduled slot, then run the callback, forever.

	Args:
		callback: Callable run at each scheduled slot with its nominal datetime.
		schedule: Weekday, hour, minute tuples to check.
	"""
	slots = tuple(sorted(schedule))
	if not slots:
		raise ValueError("Schedule must contain at least one slot.")
	print("=== Course schedule email loop started ===")
	print(flush=True)
	# Begin strictly after process launch, so starting a daemon never replays old slots.
	target = next_run_time(datetime.datetime.now(), slots)
	while True:
		now = datetime.datetime.now()
		wait_secs = max(0.0, target.timestamp() - now.timestamp())
		target_str = target.strftime("%a %B %-d at %-I:%M%p")
		duration_str = format_duration(int(wait_secs))
		timestamp = now.strftime("%Y-%m-%d %H:%M")
		print(f"[{timestamp}] Next run: {target_str} (sleeping {duration_str})", flush=True)
		if wait_secs:
			time.sleep(wait_secs)

		print(f"\n[{target.strftime('%Y-%m-%d %H:%M')}] Running scheduled report ...", flush=True)
		callback(target)
		now = datetime.datetime.now()
		timestamp = now.strftime("%Y-%m-%d %H:%M")
		print(f"[{timestamp}] Done\n", flush=True)
		# A target-based lookup catches slots crossed while the report ran.
		target = next_run_time(target, slots)
