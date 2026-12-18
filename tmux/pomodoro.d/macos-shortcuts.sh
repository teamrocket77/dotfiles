#!/usr/bin/env bash
# macOS Siri shortcuts for pomodoro timers. Linked into start/, pause/,
# resume/, done/ and cancel/; a failed shortcut shows its error in the tmux
# status line. Both run only when WORK is set:
#   Quit Slack   when a work timer starts or resumes
#   DNDOn/Off    on while a work timer runs, off for breaks, when a timer
#                is paused, ends or is cancelled
[ "$(uname -s)" = Darwin ] || exit 0

run() {
	local out msg
	if ! out=$(shortcuts run "$1" 2>&1); then
		# display-message expands formats, so a literal # must be doubled.
		msg=${out%%$'\n'*}
		tmux display-message -d 10000 "pomodoro: shortcut $1 failed: ${msg//\#/##}"
	fi
}

# tmux runs hooks through sh, so WORK from ~/.zshenv is only there if tmux
# inherited it; zsh reads ~/.zshenv on every start.
work=${WORK-$(zsh -c 'printf %s "${WORK-}"' 2>/dev/null)}

[ -n "$work" ] || exit 0

case $POMO_EVENT:$POMO_KIND in
	start:work | resume:work) run DNDOn; run "Quit Slack" ;;
	*) run DNDOff ;;
esac
