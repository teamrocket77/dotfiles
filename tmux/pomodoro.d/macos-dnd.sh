#!/usr/bin/env bash
# macOS Do Not Disturb for pomodoro timers, through the DNDOn and DNDOff Siri
# shortcuts: on while a work timer runs, off for breaks, when a timer ends and
# when it is cancelled. Linked into start/, done/ and cancel/. A failed
# shortcut shows its error in the tmux status line.
[ "$(uname -s)" = Darwin ] || exit 0

case $POMO_EVENT:$POMO_KIND in
	start:work) shortcut=DNDOn ;;
	*) shortcut=DNDOff ;;
esac

if ! out=$(shortcuts run "$shortcut" 2>&1); then
	# display-message expands formats, so a literal # must be doubled.
	msg=${out%%$'\n'*}
	tmux display-message -d 10000 "pomodoro: shortcut $shortcut failed: ${msg//\#/##}"
fi
