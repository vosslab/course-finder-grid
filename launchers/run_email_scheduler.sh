#!/bin/bash

# Keep one email scheduler running inside tmux.
RESTART_DELAY=60
REFRESH_BASELINE_ON=0
if [ "$#" -eq 2 ]; then
	LOOP_ARGS=(--term "$2")
	REFRESH_BASELINE_ON=1
elif [ "$#" -eq 3 ] && [ "$2" = "--config" ]; then
	LOOP_ARGS=(--config "$3")
elif [ "$#" -eq 3 ] && { [ "$3" = "--skip-baseline-refresh" ] || [ "$3" = "--no-prime" ]; }; then
	LOOP_ARGS=(--term "$2")
else
	echo "Usage: $0 STARTUP_STATUS_FILE {TERM_CODE [--skip-baseline-refresh|--no-prime] | --config FILE}"
	exit 1
fi
STARTUP_STATUS_FILE="$1"
trap 'exit 130' INT
trap 'exit 143' TERM

log_supervisor_event() {
	if ! python3 -m course_scheduling.report_logging "$1"; then
		echo "$(date '+%Y-%m-%d %H:%M:%S') WARNING $1"
	fi
}

write_startup_status() {
	TEMP_STATUS_FILE="${STARTUP_STATUS_FILE}.tmp"
	printf '%s\n' "$1" > "$TEMP_STATUS_FILE"
	mv "$TEMP_STATUS_FILE" "$STARTUP_STATUS_FILE"
}

check_report_config() {
	if [ "${LOOP_ARGS[0]}" = "--config" ] && ! CONFIG_ERROR="$(
		python3 launchers/email_schedule_report.py "${LOOP_ARGS[@]}" --check-config 2>&1
	)"; then
		log_supervisor_event "$CONFIG_ERROR"
		return 1
	fi
}

test_mail_transport() {
	# Gate each scheduler launch on a real test through its Mail helper (ASVS 16.5.3).
	if ! python3 test_email_permission.py; then
		log_supervisor_event "$1"
		return 1
	fi
}

if ! check_report_config; then
	write_startup_status "invalid-config"
	exit 1
fi
if ! test_mail_transport "CourseFinderMailer startup test failed; scheduler not started"; then
	write_startup_status "failed"
	exit 1
fi
write_startup_status "ready"

if [ "$REFRESH_BASELINE_ON" -eq 1 ]; then
	python3 launchers/email_schedule_report.py "${LOOP_ARGS[@]}" --refresh-baseline
	case "$?" in
		0) ;;
		130) exit 130 ;;
		143) exit 143 ;;
		*) log_supervisor_event "Baseline refresh failed. Starting scheduler with existing cache." ;;
	esac
fi

while true; do
	python3 launchers/email_schedule_report.py --loop "${LOOP_ARGS[@]}"
	EXIT_CODE=$?
	# Signal exits are intentional and should not be restarted.
	if [ "$EXIT_CODE" -eq 130 ] || [ "$EXIT_CODE" -eq 143 ]; then
		exit "$EXIT_CODE"
	fi
	log_supervisor_event "Email scheduler exited with status $EXIT_CODE; retesting Mail and restarting in $RESTART_DELAY seconds"
	sleep "$RESTART_DELAY"
	if ! check_report_config || ! test_mail_transport "CourseFinderMailer restart test failed; scheduler stopped"; then
		exit 1
	fi
done
