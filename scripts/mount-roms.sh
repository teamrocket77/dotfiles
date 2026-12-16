#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
	echo "mount-roms.sh: macOS only (detected $(uname -s))" >&2
	exit 1
fi

ROM_SERVER="${ROM_SERVER:-192.168.0.194}"
ROM_EXPORT="${ROM_EXPORT:-/kyogre/roms}"
ROM_MOUNT="${ROM_MOUNT:-$HOME/roms}"
NFS_OPTS="vers=4.1,port=2049,tcp,rw,soft,intr,nfc"
ACTION="${1:-mount}"

is_mounted() {
	mount | grep -Fq " on ${ROM_MOUNT} ("
}

case "$ACTION" in
	mount)
		mkdir -p "$ROM_MOUNT"
		if is_mounted; then
			echo "Already mounted at $ROM_MOUNT"
			exit 0
		fi
		echo "Mounting ${ROM_SERVER}:${ROM_EXPORT} -> ${ROM_MOUNT} (NFSv4)..."
		if ! mount -t nfs -o "$NFS_OPTS" "${ROM_SERVER}:${ROM_EXPORT}" "$ROM_MOUNT" 2>/dev/null; then
			sudo mount -t nfs -o "$NFS_OPTS" "${ROM_SERVER}:${ROM_EXPORT}" "$ROM_MOUNT"
		fi
		echo "Mounted at $ROM_MOUNT"
		;;
	unmount|umount)
		if ! is_mounted; then
			echo "Not mounted: $ROM_MOUNT"
			exit 0
		fi
		echo "Unmounting ${ROM_MOUNT}..."
		if ! umount "$ROM_MOUNT" 2>/dev/null; then
			sudo umount "$ROM_MOUNT"
		fi
		echo "Unmounted $ROM_MOUNT"
		;;
	status)
		if is_mounted; then
			mount | grep -F " on ${ROM_MOUNT} ("
		else
			echo "Not mounted: $ROM_MOUNT"
			exit 1
		fi
		;;
	-h|--help)
		echo "Usage: mount-roms.sh [mount|unmount|status]"
		echo "Env overrides: ROM_SERVER (default 192.168.0.194; Tailscale: 100.122.66.79), ROM_MOUNT (default \$HOME/roms)"
		;;
	*)
		echo "Usage: mount-roms.sh [mount|unmount|status]" >&2
		exit 1
		;;
esac
