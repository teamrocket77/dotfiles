#!/bin/zsh
# Re-render aerospace.toml, reload AeroSpace, and report the result as a
# notification. Keys run through exec-and-forget, which shows no output, so
# without this a failed render is silent. The last run's output is kept in
# $log; clicking the notification opens it.
log=~/Library/Logs/aerospace-reload.log

notify() {
	if (( $+commands[terminal-notifier] )); then
		terminal-notifier -title AeroSpace -message "$1" -open "file://$log"
	else
		osascript -e 'on run argv' -e 'display notification (item 1 of argv) with title "AeroSpace"' -e 'end run' "$1"
	fi
}

if out=$(ruby ${0:A:h}/aerospace.rb 2>&1 && aerospace reload-config 2>&1); then
	print -r -- "$(date '+%F %T') ok"$'\n'"$out" > $log
	notify "Config rendered and reloaded"
else
	print -r -- "$(date '+%F %T') failed"$'\n'"$out" > $log
	notify "Reload failed: $out"
fi
