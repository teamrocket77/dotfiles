#!/usr/bin/env bash
# Fuzzy-pick a tmux window and jump to it, with a live preview of its active
# pane. Invoked from tmux.conf as a popup:
#   prefix w : windows in this session, labelled by window name
#   prefix W : (-a) windows in every session, labelled session:window
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# Each line: "<target>\t<label>" -- fzf shows the label, we keep the target.
if [ "${1:-}" = -a ]; then
	list=(list-windows -a -F '#{session_name}:#{window_index}	#{session_name}:#{window_name}')
	prompt='all windows> '
else
	list=(list-windows -F '#{session_name}:#{window_index}	#{window_index}: #{window_name}')
	prompt='windows> '
fi

if ! selection=$(
	tmux "${list[@]}" |
		fzf --delimiter='\t' --with-nth=2 --reverse --prompt="$prompt" \
			--preview='tmux capture-pane -ep -t {1}' --preview-window=right,60%
); then
	exit 0
fi
[ -n "$selection" ] || exit 0

# switch-client to session:index also selects that window.
tmux switch-client -t "${selection%%$'\t'*}"
