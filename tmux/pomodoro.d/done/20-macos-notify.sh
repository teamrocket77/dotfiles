#!/usr/bin/env bash
# macOS notification when a pomodoro timer ends, with buttons for what's next.
# Numbered 20- so it runs after 10-macos-shortcuts.sh has turned DND off; the
# next timer starts in the background so this hook ends at the click.
[ "$(uname -s)" = Darwin ] || exit 0

pomo="$HOME/.config/tmux/pomodoro.sh"
notify="$HOME/.config/tmux/notify.sh"

if [ "$POMO_KIND" = work ]; then
	choice=$("$notify" -t Pomodoro -g pomodoro -a "Break,Again" "$POMO_MINUTES minutes of work done")
	case $choice in
		Break) "$pomo" start break & ;;
		Again) "$pomo" start work "$POMO_MINUTES" & ;;
	esac
else
	choice=$("$notify" -t Pomodoro -g pomodoro -a "Work" "Break over")
	[ "$choice" = Work ] && "$pomo" start work &
fi
