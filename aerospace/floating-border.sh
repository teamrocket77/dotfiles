#!/bin/zsh
# Outline the focused window when it floats, so it stands out from the tiles.
# Runs on every focus change and after the float toggle. borders (JankyBorders)
# passes the settings to its running instance, or becomes the instance if none
# is running yet.
(( $+commands[borders] )) || exit 0

if [[ $(aerospace list-windows --focused --format '%{window-layout}' 2>/dev/null) == floating ]]; then
	color=0xffff9e3b
else
	color=0x00000000
fi
borders width=6.0 active_color=$color inactive_color=0x00000000
