#!/usr/bin/env bash
# Fuzzy-pick a worktree under ~/code/*/.git/wt/ and set the calling pane's
# @label (shown on its border) to <repo>:<branch>. Invoked from tmux.conf as a
# popup on prefix b; the pane is passed in because the popup has its own.
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
pane=$1

# Each line: "<path>\t<repo>/<worktree>" -- fzf shows the second field.
if ! selection=$(
	for wt in "$HOME"/code/*/.git/wt/*/; do
		wt=${wt%/}
		repo=${wt%/.git/wt/*}
		printf '%s\t%s/%s\n' "$wt" "${repo##*/}" "${wt##*/}"
	done |
		fzf --delimiter='\t' --with-nth=2 --reverse --prompt='worktree label> ' \
			--preview='git -C {1} log --oneline -8 --decorate' --preview-window=right,55%
); then
	exit 0
fi

wt=${selection%%$'\t'*}
repo=${wt%/.git/wt/*}
branch=$(git -C "$wt" branch --show-current 2>/dev/null || true)
tmux set -p -t "$pane" @label "${repo##*/}:${branch:-${wt##*/}}"
