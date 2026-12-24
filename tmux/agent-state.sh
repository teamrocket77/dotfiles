#!/usr/bin/env bash
# Usage: agent-state.sh hook | scan
# Keeps each tmux pane's AI agent state in the pane option @agent_state: busy (running),
# wait (needs you: an approval or a question) or idle (sitting at its prompt). The status
# bar turns it into a symbol next to each session and window.
#   hook: a Claude Code hook, for every event in ~/.claude/settings.json that runs it.
#         Reads the event JSON on stdin.
#   scan: run by status-right on every status-interval. Reads the screens of agents
#         whose hooks can't report this (Antigravity, Codex, Ember, Gemini, Kimi, Grok), corrects
#         Claude where no hook fires (Esc ends a turn without Stop; an approved tool runs
#         with no event until it finishes), and clears panes whose agent has exited.
# Screen patterns follow tmux-ccm (github.com/yohasebe/tmux-ccm), which measured them.
set -uo pipefail
# The screen patterns match multibyte characters (✻ … ↑/↓ ─), which needs a UTF-8 locale.
export LC_ALL=en_US.UTF-8

set_state() { # <pane> <state, or empty to unset>
  if [[ -n $2 ]]; then tmux set -p -t "$1" @agent_state "$2"; else tmux set -p -u -t "$1" @agent_state; fi
}

hook() {
  [[ -n ${TMUX_PANE:-} ]] || return 0
  local state
  state=$(jq -r '.hook_event_name as $e | (.notification_type // "") as $t |
    if $e == "UserPromptSubmit" or $e == "PostToolUse" then "busy"
    elif $e == "PermissionRequest" then "wait"
    elif $e == "Notification" and ($t == "permission_prompt" or $t == "elicitation_dialog") then "wait"
    elif $e == "Stop" then "idle"
    elif $e == "SessionEnd" then "none"
    else empty end')
  case $state in
    "") ;;
    none) set_state "$TMUX_PANE" "" ;;
    *) set_state "$TMUX_PANE" "$state" ;;
  esac
}

# Each classifier reads the pane's visible non-empty lines in $lines and its current state
# in $state, and sets $new to the new state, or leaves it empty when the screen doesn't say.
# Pure bash, no forks: scan runs every status-interval over every agent pane.

# True if any of the last <n> lines matches <regex> (case-insensitive).
tail_has() { # <n> <regex>
  local l start=$(( ${#lines[@]} > $1 ? ${#lines[@]} - $1 : 0 ))
  for l in "${lines[@]:start}"; do [[ $l =~ $2 ]] && return 0; done
  return 1
}

claude_state() {
  # The working line: "✻ Galloping… (1m 55s · ↓ 7.5k tokens)", above the prompt box.
  local spinner='^[^[:space:]] [[:alpha:]][[:alpha:] ]*… \('
  # A dialog's key hint ("Esc to cancel · Tab to amend") sits at the bottom of the screen.
  if [[ $state == wait ]] && tail_has 10 'esc to cancel'; then new="wait"
  elif tail_has ${#lines[@]} "$spinner"; then new=busy
  else new=idle
  fi
}

codex_state() {
  local n=${#lines[@]} i composer=""
  (( n )) || return
  # A dialog's key hint ("Press enter to confirm or esc to cancel") is the last line.
  [[ ${lines[n-1]} =~ (^|[^[:alpha:]])enter[^[:alpha:]].*esc([^[:alpha:]]|$) ]] && { new="wait"; return; }
  for (( i = n - 1; i >= 0; i-- )); do [[ ${lines[i]} == ›* ]] && { composer=$i; break; }; done
  [[ -n $composer ]] || return
  # The working line ("Working (5m 09s • esc to interrupt)") sits just above the composer.
  for (( i = composer - 1; i >= 0 && i >= composer - 6; i-- )); do
    [[ ${lines[i]} =~ ^[a-z][a-z\ ]*\ \([^()]*esc\ to\ interrupt\) ]] && { new=busy; return; }
  done
  new=idle
}

agy_state() {
  local n=${#lines[@]} last prev i
  (( n >= 4 )) || return
  last=${lines[n-1]} prev=${lines[n-2]}
  # A menu (an approval, the folder-trust question): "↑/↓ Navigate · …" above the last
  # line, with its selected item, "> …", a few lines up.
  if [[ $prev =~ ^[[:space:]]*↑/↓[[:space:]]+[^[:space:]] ]]; then
    for (( i = n - 3; i >= 0 && i >= n - 12; i-- )); do
      [[ ${lines[i]} =~ ^─{20,} ]] && break
      [[ ${lines[i]} =~ ^\>[[:space:]]+[^[:space:]] ]] && { new="wait"; return; }
    done
  fi
  # The footer: "esc to cancel" while a turn runs, "? for shortcuts" at the prompt.
  if [[ $last =~ ^esc\ to\ [[:alpha:]] ]]; then new=busy
  elif [[ $last =~ ^\?[[:space:]]+[[:alpha:]] ]]; then new=idle
  fi
}

ember_state() {
  # Ember has no shell hooks. An approval ("Enter confirm · …") or a question
  # ("Enter answer · …") puts its key hint in the footer at the bottom of the screen.
  if tail_has 4 '^[[:space:]]*enter (confirm|answer) '; then new="wait"
  # The working line: "⣟ running 1 tool... (2m 49s)", a braille spinner above the composer.
  elif tail_has 12 '^[⠀-⣿] .*\(([0-9]+h )?([0-9]+m )?[0-9]+s\)'; then new=busy
  else new=idle
  fi
}

# Gemini, Kimi and Grok: no measured screen to read a wait from, only a running turn.
other_state() {
  if tail_has 8 'esc to (cancel|interrupt)'; then new=busy; else new=idle; fi
}

scan() {
  local pane cmd state new l
  shopt -s nocasematch
  while read -r pane cmd state; do
    case $cmd in
      claude | codex | agy | ember | gemini | kimi | kimi-code | grok | grok-*) ;;
      *) [[ -n $state ]] && set_state "$pane" ""; continue ;;
    esac
    # A Claude turn always starts with a hook, so only a running or waiting Claude needs
    # its screen read; a new one is sitting at its prompt.
    if [[ $cmd == claude && $state != busy && $state != wait ]]; then
      [[ -z $state ]] && set_state "$pane" idle
      continue
    fi
    lines=()
    while IFS= read -r l; do [[ $l == *[![:space:]]* ]] && lines+=("$l"); done \
      < <(tmux capture-pane -p -t "$pane")
    new=""
    case $cmd in
      claude) claude_state ;;
      codex) codex_state ;;
      agy) agy_state ;;
      ember) ember_state ;;
      *) other_state ;;
    esac
    [[ -n $new && $new != "$state" ]] && set_state "$pane" "$new"
  done < <(tmux list-panes -a -F '#{pane_id} #{pane_current_command} #{@agent_state}')
}

case ${1:-} in
  hook) hook ;;
  scan) scan ;;
  *) echo "Usage: agent-state.sh hook | scan" >&2; exit 2 ;;
esac
exit 0
