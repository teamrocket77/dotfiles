#!/usr/bin/env bash
# Usage: ask.sh [-t timeout-seconds] questions.json
# Posts a notification; clicking it opens the questions in ask.js's dialogs.
# Waits for the answers and prints them as JSON:
#   {"status": "answered" | "tmux" | "timeout", "answers": {...}}
# "Open tmux" in a dialog stops there and brings the calling tmux pane
# ($TMUX_PANE) to the front. The timeout defaults to 1800 seconds.
#
# Internal: ask.sh --show questions.json answers.json [pane] runs the dialogs
# (the notification's click action).
set -uo pipefail
dir=$(cd "$(dirname "$0")" && pwd)

focus_pane() {
  open -b com.mitchellh.ghostty
  local pane=${1:-} tmux
  if [[ -n $pane ]] && tmux=$(command -v tmux); then
    "$tmux" switch-client -t "$pane"; "$tmux" select-window -t "$pane"; "$tmux" select-pane -t "$pane"
  fi
}

if [[ ${1:-} == --show ]]; then
  q=$2 a=$3 pane=${4:-} repo=${5:-}
  exec 2>>"${q%.json}.log"
  echo "$(date '+%T') --show started" >&2
  out=$(osascript -l JavaScript "$dir/ask.js" "$q" "$repo" 2>&1) || out=$(jq -nc --arg e "$out" '{status: "error", error: $e}')
  printf '%s\n' "$out" >"$a.tmp" && mv "$a.tmp" "$a"
  jq -e '.status == "tmux" or .status == "error"' "$a" >/dev/null 2>&1 && focus_pane "$pane"
  exit 0
fi

timeout=1800
while getopts t: opt; do
  case $opt in
    t) timeout=$OPTARG ;;
    *) echo "Usage: ask.sh [-t timeout-seconds] questions.json" >&2; exit 2 ;;
  esac
done
shift $((OPTIND - 1))
q=${1:?questions.json required}
jq -e '.questions | length > 0' "$q" >/dev/null || { echo "ask.sh: $q has no questions" >&2; exit 2; }

a="${q%.json}.answers.json"
rm -f "$a"
title=$(jq -r '.title // "Questions"' "$q")
remote=$(git remote get-url origin 2>/dev/null) && repo=$(basename -s .git "$remote") || repo=$(basename "$PWD")
count=$(jq '.questions | length' "$q")
click=$(printf '%q ' "$dir/ask.sh" --show "$q" "$a" "${TMUX_PANE:-}" "$repo")

terminal-notifier -title "$repo" -subtitle "$title" -message "$count question(s) from Claude. Click to answer." \
  -group "claude-ask-$$" -sound Glass -execute "$click" >/dev/null

for ((i = 0; i < timeout; i++)); do
  [[ -f $a ]] && { cat "$a"; exit 0; }
  sleep 1
done
terminal-notifier -remove "claude-ask-$$" >/dev/null
echo '{"status": "timeout", "answers": {}}'
