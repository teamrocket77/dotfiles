#!/usr/bin/env bash
# Register every tmux window with a pane running Claude Code as a ccm project,
# so sessions started outside ccm (or before it was installed) show up in its
# dashboard and status icon. ccm only tracks windows it opened or was told
# about. Safe to re-run: windows already tagged are skipped.
#
# ccm register acts on the session of $TMUX_PANE, so each call is pointed at a
# pane in the target window; that is what lets one run cover every session.
ccm="$HOME/.config/tmux/plugins/tmux-ccm/ccm"
[ -x "$ccm" ] || exit 0

tmux list-panes -a -F '#{window_id}	#{pane_id}	#{window_index}	#{pane_current_command}	#{@ccm_project}' |
	awk -F'\t' '$4 == "claude" && $5 == "" && !seen[$1]++ { print $2 "\t" $3 }' |
	while IFS=$'\t' read -r pane index; do
		TMUX_PANE=$pane "$ccm" register "$index" </dev/null
	done
