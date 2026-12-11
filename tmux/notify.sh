#!/usr/bin/env bash
# Usage: notify.sh [-t title] [-s subtitle] [-u url] [-g group] [-q] [-a actions] message
# Raises a macOS notification. Clicking it opens -u, or else brings the calling
# tmux pane ($TMUX_PANE) to the front in Ghostty. The title defaults to the
# current git repo's name. -g makes a newer notification replace an older one
# with the same group. -q plays no sound. -a adds buttons (comma-separated, such
# as Done,Dismiss), waits for a click and prints the button's title, or
# @CLOSED or @ACTIONCLICKED; clicking the body also brings the pane forward.
set -uo pipefail
title="" subtitle="" url="" group="" actions="" sound=Glass
while getopts t:s:u:g:qa: opt; do
  case $opt in
    t) title=$OPTARG ;;
    s) subtitle=$OPTARG ;;
    u) url=$OPTARG ;;
    g) group=$OPTARG ;;
    q) sound="" ;;
    a) actions=$OPTARG ;;
    *) echo "Usage: notify.sh [-t title] [-s subtitle] [-u url] [-g group] [-q] [-a actions] message" >&2; exit 2 ;;
  esac
done
shift $((OPTIND - 1))
message=${1:?message required}
if [[ -z $title ]]; then
  remote=$(git remote get-url origin 2>/dev/null) && title=$(basename -s .git "$remote") || title=$(basename "$PWD")
fi

if ! command -v terminal-notifier >/dev/null; then
  esc() { local s=${1//\\/\\\\}; echo "${s//\"/\\\"}"; }
  osascript -e "display notification \"$(esc "$message")\" with title \"$(esc "$title")\" subtitle \"$(esc "$subtitle")\"${sound:+ sound name \"$sound\"}"
  exit
fi

args=(-title "$title" -message "$message")
[[ -n $subtitle ]] && args+=(-subtitle "$subtitle")
[[ -n $group ]] && args+=(-group "$group")
[[ -n $sound ]] && args+=(-sound "$sound")
if [[ -n $url ]]; then
  args+=(-open "$url")
else
  back="open -b com.mitchellh.ghostty"
  if [[ -n ${TMUX_PANE:-} ]] && tmux=$(command -v tmux); then
    back+="; $tmux switch-client -t $TMUX_PANE; $tmux select-window -t $TMUX_PANE; $tmux select-pane -t $TMUX_PANE"
  fi
  [[ -z $actions ]] && args+=(-execute "$back")
fi
if [[ -z $actions ]]; then
  terminal-notifier "${args[@]}" >/dev/null
  exit
fi
choice=$(terminal-notifier "${args[@]}" -action "$actions")
[[ $choice == @ACTIONCLICKED && -z $url ]] && bash -c "$back"
echo "$choice"
