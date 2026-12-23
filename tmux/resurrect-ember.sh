#!/usr/bin/env bash
# tmux-resurrect post-save-layout hook: pin each Ember pane to its own chat.
#
# A running ember holds its transcript open at
# ~/.ember/sessions/<encoded-cwd>/<uuid>.jsonl. For every pane running ember,
# find that uuid and rewrite the pane's saved command to
# `ember --resume <uuid>`, so restore reopens the same chat in the same pane.
# Panes whose uuid can't be found keep `ember --resume` (the picker).
#
# $1: the resurrect save file. Pane lines are tab-separated:
# pane, session, window, window_active, window_flags, pane_index, title,
# :path, pane_active, command, :full_command

file="$1"
[ -f "$file" ] || exit 0

# Print the session uuid held open by ember process $1, newest transcript first.
ember_uuid() {
	lsof -Fn -p "$1" 2>/dev/null |
		sed -n 's,^n\(.*/\.ember/sessions/.*/[0-9a-f-]\{36\}\.jsonl\)$,\1,p' |
		xargs -r ls -t 2>/dev/null |
		head -1 |
		sed 's,.*/\([0-9a-f-]\{36\}\)\.jsonl$,\1,'
}

# Print the pid of the ember process on pane tty $1. Uses the tty, not
# `pgrep -P`, because macOS pgrep never lists its own ancestors.
ember_pid() {
	ps -t "${1#/dev/}" -o pid=,comm= 2>/dev/null |
		awk '$2 ~ /(^|\/)ember$/ { print $1; found = 1; exit } END { exit !found }'
}

map=$(mktemp)
trap 'rm -f "$map" "$file.ember.tmp"' EXIT

tmux list-panes -a -F '#{session_name}	#{window_index}	#{pane_index}	#{pane_tty}	#{pane_current_command}' |
	while IFS=$'\t' read -r session window pane tty cmd; do
		[ "$cmd" = ember ] || continue
		epid=$(ember_pid "$tty") || continue
		uuid=$(ember_uuid "$epid")
		[ -n "$uuid" ] && printf '%s\t%s\t%s\t%s\n' "$session" "$window" "$pane" "$uuid"
	done >"$map"

awk -F'\t' -v OFS='\t' -v map="$map" '
	BEGIN { while ((getline line < map) > 0) { split(line, f, "\t"); uuid[f[1] SUBSEP f[2] SUBSEP f[3]] = f[4] } }
	$1 == "pane" && $10 == "ember" {
		u = uuid[$2 SUBSEP $3 SUBSEP $6]
		$11 = ":ember --resume" (u != "" ? " " u : "")
	}
	{ print }
' "$file" >"$file.ember.tmp" && mv "$file.ember.tmp" "$file"
