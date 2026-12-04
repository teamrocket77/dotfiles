#!/bin/zsh
# Put every window back the way aerospace.toml's [[on-window-detected]] rules
# place it on launch: flatten and re-tile each workspace, un-float every window,
# then replay each window's rule. 'close' commands are skipped so a restore
# never quits an app. Pass --dry-run to print the commands instead.
setopt no_unset

[[ ${1-} == --dry-run ]] && dry_run=1 || dry_run=
run() {
	if [[ -n $dry_run ]]; then print -r -- "aerospace $*"; else aerospace "$@"; fi
}

config=${0:A:h}/aerospace.toml

# app id -> its rule's commands, newline-separated. Only the first matching
# rule counts, as in AeroSpace.
typeset -A first_rule commands
while IFS=$'\t' read -r index app cmd; do
	: ${first_rule[$app]:=$index}
	[[ ${first_rule[$app]} == $index ]] && commands[$app]+=$cmd$'\n'
done < <(yq -p toml -oy '
	.["on-window-detected"] | to_entries | .[] | select(.value.if["app-id"])
	| (.key | tostring) as $i | .value.if["app-id"] as $a
	| ([] + .value.run)[] | $i + "	" + $a + "	" + .' "$config")

focused=$(aerospace list-windows --focused --format '%{window-id}' 2>/dev/null)
windows=("${(@f)$(aerospace list-windows --all --format '%{window-id}|%{workspace}|%{app-bundle-id}')}")

for ws in ${(u)${windows[@]#*|}%%|*}; do
	run flatten-workspace-tree --workspace $ws
	run layout --workspace $ws --root tiles
done

for line in $windows; do
	IFS='|' read -r id ws app <<< $line
	run layout --window-id $id tiling
	for cmd in ${(f)${commands[$app]-}}; do
		words=(${(z)cmd})
		case $words[1] in
			close*) ;;
			# Look the workspace up again: an earlier command may have moved the window.
			flatten-workspace-tree)
				ws=$(aerospace list-windows --all --format '%{window-id}|%{workspace}' | awk -F'|' -v id=$id '$1 == id { print $2 }')
				run flatten-workspace-tree --workspace $ws
				;;
			*) run $words[1] --window-id $id $words[2,-1] ;;
		esac
	done
done

[[ -n $focused ]] && run focus --window-id $focused
