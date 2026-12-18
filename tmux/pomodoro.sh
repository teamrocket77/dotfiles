#!/usr/bin/env bash
# Pomodoro timer counted down in the tmux status bar:
#   pomodoro.sh toggle                  start a work timer, or cancel the running or paused one
#   pomodoro.sh start [work|break] [N]  N minutes; defaults to @pomo_minutes (40)
#                                       or @pomo_break_minutes (5)
#   pomodoro.sh pause                   pause the running timer, or resume a paused one
#   pomodoro.sh cancel                  cancel the running or paused timer
# The end time lives in the @pomo_end server option; status-right counts down
# from it without running anything. A paused timer has no @pomo_end, only the
# seconds it had left in @pomo_left. Every executable in pomodoro.d/<event>/
# runs on that event (start, pause, resume, done, cancel) with POMO_EVENT,
# POMO_KIND (work or break) and POMO_MINUTES set, so platform-specific hooks
# guard themselves.
# Hooks run one after another in name order (10-… before 20-…), so a hook
# that waits, like a notification with buttons, belongs last.
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

hooks_dir="$HOME/.config/tmux/pomodoro.d"
kind="" minutes=""

opt() { tmux show -gqv "$1"; }

run_hooks() {
	local event=$1 hook
	# In the background as a whole, so the timer never waits on a hook.
	(
		for hook in "$hooks_dir/$event"/*; do
			[ -x "$hook" ] || continue
			POMO_EVENT=$event POMO_KIND=$kind POMO_MINUTES=$minutes "$hook" </dev/null >/dev/null 2>&1 || true
		done
	) &
}

start() {
	kind=${1:-work}
	case $kind in
		work) minutes=${2:-$(opt @pomo_minutes)}; minutes=${minutes:-40} ;;
		break) minutes=${2:-$(opt @pomo_break_minutes)}; minutes=${minutes:-5} ;;
		*) tmux display-message "pomodoro: kind must be work or break, not '$kind'"; exit 2 ;;
	esac
	if ! [[ $minutes =~ ^[1-9][0-9]*$ ]]; then
		tmux display-message "pomodoro: minutes must be a whole number, not '$minutes'"
		exit 2
	fi

	tmux set -g @pomo_kind "$kind" \; set -g @pomo_length "$minutes"
	run_hooks start
	countdown $(($(date +%s) + minutes * 60))
}

# Counts down to the epoch in $1, then fires done.
countdown() {
	local end=$1
	tmux set -g @pomo_end "$end" \; set -gu @pomo_left

	# Short sleeps against the wall clock: a single long sleep stalls while the
	# Mac is asleep. A pause, cancel or newer timer changes @pomo_end, ending
	# this one.
	while [ "$(date +%s)" -lt "$end" ]; do
		sleep 15
		[ "$(opt @pomo_end)" = "$end" ] || exit 0
	done

	tmux set -gu @pomo_end \; display-message -d 5000 "pomodoro: $kind done ($minutes min)"
	run_hooks "done"
}

pause() {
	local end left
	end=$(opt @pomo_end) left=$(opt @pomo_left)
	kind=$(opt @pomo_kind) minutes=$(opt @pomo_length)
	if [ -n "$end" ]; then
		left=$((end - $(date +%s)))
		[ "$left" -gt 0 ] || return 0
		# Unsetting @pomo_end ends the running countdown loop.
		tmux set -gu @pomo_end \; set -g @pomo_left "$left" \; display-message "pomodoro: $kind paused"
		run_hooks pause
	elif [ -n "$left" ]; then
		tmux display-message "pomodoro: $kind resumed"
		run_hooks resume
		countdown $(($(date +%s) + left))
	fi
}

cancel() {
	[ -n "$(opt @pomo_end)$(opt @pomo_left)" ] || return 0
	kind=$(opt @pomo_kind) minutes=$(opt @pomo_length)
	tmux set -gu @pomo_end \; set -gu @pomo_left \; display-message "pomodoro: $kind cancelled"
	run_hooks cancel
}

case ${1:-toggle} in
	toggle) if [ -n "$(opt @pomo_end)$(opt @pomo_left)" ]; then cancel; else start work; fi ;;
	start) shift; start "$@" ;;
	pause) pause ;;
	cancel) cancel ;;
	*) echo "usage: pomodoro.sh [toggle | start [work|break] [minutes] | pause | cancel]" >&2; exit 2 ;;
esac
