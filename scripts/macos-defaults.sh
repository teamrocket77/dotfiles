#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
	echo "macos-defaults.sh: macOS only (detected $(uname -s))" >&2
	exit 1
fi

APPLY_SYSTEM=false
for arg in "$@"; do
	case "$arg" in
		--system)
			APPLY_SYSTEM=true
			;;
		-h|--help)
			echo "Usage: macos-defaults.sh [--system]"
			echo "  --system  Also apply system-level defaults via sudo (startup chime, auto-updates)"
			exit 0
			;;
		*)
			echo "Usage: macos-defaults.sh [--system]" >&2
			exit 1
			;;
	esac
done

echo "Applying macOS defaults..."

# 1. Keyboard: fastest System Settings repeat rate (2 = 30ms; set 1 for 15ms)
#    and shortest delay until repeat (15 = 225ms; lower values like 10-12 also work).
#    Disable press-and-hold accent picker and smart text substitutions.
defaults write NSGlobalDomain KeyRepeat -int 2
defaults write NSGlobalDomain InitialKeyRepeat -int 15
defaults write NSGlobalDomain ApplePressAndHoldEnabled -bool false
defaults write NSGlobalDomain NSAutomaticCapitalizationEnabled -bool false
defaults write NSGlobalDomain NSAutomaticDashSubstitutionEnabled -bool false
defaults write NSGlobalDomain NSAutomaticPeriodSubstitutionEnabled -bool false
defaults write NSGlobalDomain NSAutomaticSpellingCorrectionEnabled -bool false
defaults write NSGlobalDomain NSTextShowsControlCharacters -bool false

# 2. Global UI & save dialogs:
defaults write NSGlobalDomain AppleShowAllExtensions -bool true
defaults write NSGlobalDomain NSAutomaticWindowAnimationsEnabled -bool false
defaults write NSGlobalDomain NSDocumentSaveNewDocumentsToCloud -bool false

# 3. Finder:
#    - Show all files (including dotfiles) and filename extensions
#    - Default search scope to current folder ("SCcf")
#    - Disable warning when changing a file extension
#    - Show path bar and status bar (item count + remaining disk space)
#    - Prefer opening folders in tabs instead of new windows
defaults write com.apple.finder AppleShowAllExtensions -bool true
defaults write com.apple.finder AppleShowAllFiles -bool true
defaults write com.apple.finder FXDefaultSearchScope -string "SCcf"
defaults write com.apple.finder FXEnableExtensionChangeWarning -bool false
defaults write com.apple.finder ShowPathbar -bool true
defaults write com.apple.finder ShowStatusBar -bool true
defaults write com.apple.finder FinderSpawnTab -bool true

# 4. Trackpad: enable three-finger drag (built-in + Bluetooth Magic Trackpad)
#    and disable conflicting tap-to-drag / drag-lock options.
for domain in \
	com.apple.AppleMultitouchTrackpad \
	com.apple.driver.AppleBluetoothMultitouch.trackpad; do
	defaults write "$domain" TrackpadThreeFingerDrag -bool true
	defaults write "$domain" Dragging -bool false
	defaults write "$domain" DragLock -bool false
done

# 5. Safari: prevent auto-opening safe downloads (requires Full Disk Access for terminal).
defaults write com.apple.Safari AutoOpenSafeDownloads -bool false 2>/dev/null \
	|| echo "Note: skipped Safari AutoOpenSafeDownloads (grant your terminal Full Disk Access to apply)"

# 6. Optional system-level defaults (requires sudo).
if [[ "$APPLY_SYSTEM" == true ]]; then
	sudo nvram StartupMute=%01
	sudo defaults write /Library/Preferences/com.apple.SoftwareUpdate AutomaticallyInstallMacOSUpdates -bool false
else
	echo "Skipping system-level defaults (run with --system to mute startup chime and disable automatic macOS updates via sudo)."
fi

# Apply changes immediately where supported.
ACTIVATE_SETTINGS="/System/Library/PrivateFrameworks/SystemAdministration.framework/Resources/activateSettings"
if [[ -x "$ACTIVATE_SETTINGS" ]]; then
	"$ACTIVATE_SETTINGS" -u
fi

killall Finder 2>/dev/null || true

echo "Done. Note: reopen running apps (or log out/in) if key repeat or 3-finger drag does not take effect immediately."
