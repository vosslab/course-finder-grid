#!/bin/bash

# Launch the course schedule mail daemon on the default tmux server.
SESSION_NAME="cfmail"
REPO_ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
LOGFILE="$REPO_ROOT/logs/email_schedule_report.log"
MAILER_EXECUTABLE="$REPO_ROOT/CourseFinderMailer.app/Contents/MacOS/CourseFinderMailer"
TERM_CODE="202720"
SCHEDULER_ARGS=("$TERM_CODE")

if [ "$#" -eq 1 ] && { [ "$1" = "--skip-baseline-refresh" ] || [ "$1" = "--no-prime" ]; }; then
	SCHEDULER_ARGS+=("$1")
elif [ "$#" -eq 2 ] && [ "$1" = "--config" ]; then
	CONFIG_PATH="$2"
	if [[ "$CONFIG_PATH" != /* ]]; then
		CONFIG_PATH="$PWD/$CONFIG_PATH"
	fi
	SCHEDULER_ARGS=(--config "$CONFIG_PATH")
elif [ "$#" -ne 0 ]; then
	echo "Usage: $0 [--config FILE | --skip-baseline-refresh | --no-prime]"
	exit 1
fi

if [ ! -x "$MAILER_EXECUTABLE" ]; then
	echo "ERROR: CourseFinderMailer.app is missing or not executable."
	echo "Build it first: ./build_course_finder_mailer.sh"
	exit 1
fi
if tmux has-session -t "=cfmail" 2>/dev/null; then
	echo "Session 'cfmail' already running. Attach with: tmux attach -t cfmail"
	exit 0
fi
if tmux -L cfmail has-session -t "=cfmail" 2>/dev/null; then
	echo "ERROR: The daemon is still running on the isolated tmux server."
	echo "Stop it first: tmux -L cfmail kill-session -t cfmail"
	exit 1
fi
if tmux -L course_email_daemon has-session -t "=course_email" 2>/dev/null; then
	echo "ERROR: The daemon is still running under its previous tmux names."
	echo "Stop it first: tmux -L course_email_daemon kill-session -t course_email"
	exit 1
fi
if tmux has-session -t "=course_email" 2>/dev/null; then
	echo "ERROR: Stop the legacy session first: tmux kill-session -t course_email"
	exit 1
fi

echo "Starting cfmail and the Mail.app permission test."
echo "If macOS asks whether CourseFinderMailer may control Mail, click Allow."
mkdir -p "$REPO_ROOT/logs" || exit 1
# A private directory prevents a stale status file from satisfying the readiness gate.
if ! STARTUP_STATUS_DIR="$(mktemp -d "$REPO_ROOT/logs/email_scheduler_startup.XXXXXX")"; then
	echo "ERROR: Could not create the private startup-status directory."
	exit 1
fi
STARTUP_STATUS_FILE="$STARTUP_STATUS_DIR/status"
cleanup_startup_status() {
	rm -f "$STARTUP_STATUS_FILE"
	rmdir "$STARTUP_STATUS_DIR" 2>/dev/null || true
}

# Pass paths as separate arguments to tmux and the bootstrap shell (ASVS 1.2.5).
if ! tmux new-session -d -s "$SESSION_NAME" "$BASH" -c \
	'cd "$1" && source source_me.sh && shift && exec ./launchers/run_email_scheduler.sh "$@"' \
	cfmail "$REPO_ROOT" "$STARTUP_STATUS_FILE" "${SCHEDULER_ARGS[@]}"; then
	cleanup_startup_status
	echo "ERROR: tmux could not create the 'cfmail' session."
	exit 1
fi

while [ ! -f "$STARTUP_STATUS_FILE" ]; do
	if ! tmux has-session -t "=cfmail" 2>/dev/null && [ ! -f "$STARTUP_STATUS_FILE" ]; then
		cleanup_startup_status
		echo "ERROR: Session 'cfmail' exited before reporting startup status. Check $LOGFILE."
		exit 1
	fi
	sleep 1
done

IFS= read -r STARTUP_STATE < "$STARTUP_STATUS_FILE"
cleanup_startup_status
case "$STARTUP_STATE" in
	ready)
		echo "Mail.app permission test passed. Attach with: tmux attach -t cfmail"
		echo "Log: $LOGFILE"
		;;
	invalid-config)
		echo "ERROR: Report configuration is invalid. Check $LOGFILE."
		exit 1
		;;
	*)
		echo "ERROR: Mail.app permission test failed. Check $LOGFILE."
		echo "In System Settings > Privacy & Security > Automation, allow CourseFinderMailer to control Mail."
		exit 1
		;;
esac
