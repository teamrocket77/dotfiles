#!/usr/bin/env bash
# Fuzzy-search every key binding: prefix, root (no prefix) and vi copy mode.
# Each line shows the table, the key, and its description (bind -N) or its
# command when it has none. Only the key and description are searched, so the
# C-a on every prefix line doesn't match. Search only -- nothing runs. Invoked
# from tmux.conf as a popup on prefix ?.
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# rows <table> <label>: "<label>\t<key>\t<description>", mouse bindings left out.
rows() {
	tmux list-keys -Na -T "$1" -P '' | awk -v label="$2" '$1 !~ /Mouse|Wheel|Click/ {
		key = $1; $1 = ""; sub(/^ +/, "")
		printf "%-7s\t%-13s\t%s\n", label, key, $0
	}'
}

{
	rows prefix "$(tmux show -gv prefix)"
	rows root root
	rows copy-mode-vi copy
} | fzf --reverse --no-sort --delimiter='\t' --nth=2,3 --prompt='keys> ' \
	--header='^c$ finds the key c · words search descriptions · esc closes' >/dev/null || true
