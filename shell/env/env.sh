# Sourced by ~/.zshenv → runs for EVERY zsh: interactive, `zsh -c` (nvim :!,
# system()), scripts, cron. Keep it fast and side-effect-light: env vars, PATH,
# and cheap setup only. Anything interactive or subprocess-heavy (plugins, prompt,
# man/brew/xcrun) belongs in shell/rc/, sourced from .zshrc instead.

# 1. Core Environment
export XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
export WEZTERM_CONFIG_DIR="$XDG_CONFIG_HOME/wezterm"
export HISTFILE="$HOME/.zsh_history"
export HISTSIZE=100000
export SAVEHIST=100000

if [[ -f "$HOME/dotfiles/flake.nix" ]]; then
    export NH_FLAKE="$HOME/dotfiles"
    export NH_DARWIN_FLAKE="$HOME/dotfiles"
    export NH_HOME_FLAKE="$HOME/dotfiles"
elif [[ -f "$HOME/.config/dotfiles/flake.nix" ]]; then
    export NH_FLAKE="$HOME/.config/dotfiles"
    export NH_OS_FLAKE="$HOME/.config/dotfiles"
fi

# Raise the open-file limit: macOS defaults the soft limit to 256, and a tmux
# server (which inherits it from the shell that starts it) with many panes and
# agents runs out. Only raise it, never lower one that's already higher.
_nofile=$(ulimit -n)
[[ $_nofile != unlimited ]] && (( _nofile < 10240 )) && ulimit -n 10240 2>/dev/null
unset _nofile

# 2. Source personal overrides early
[[ -f ~/personal.sh ]] && source ~/personal.sh

# 3. PATH Management (Defensive style)
# In .zshenv on purpose: non-interactive shells (nvim :!, scripts) must resolve
# the same binaries as interactive ones — otherwise a function found here can't
# find the app it shells out to.
typeset -U path # zsh trick: keep PATH free of duplicate entries automatically

# A function so rc (work-init.sh / nix.zsh) can re-run it: for login shells,
# /etc/zprofile's path_helper moves the system dirs back in front after .zshenv.
_dotfiles_path() {
	# Put ARM64 Homebrew ahead of /usr/local/bin (Rosetta brew) so `brew` and
	# Homebrew formulae resolve to /opt/homebrew, while keeping Nix profiles
	# ahead of Homebrew on Nix machines.
	if [[ -z "$NIX_PROFILES" ]]; then
		path=(/opt/homebrew/{bin,sbin}(N-/) $path)
	else
		local -a _hb=(/opt/homebrew/{bin,sbin}(N-/))
		if (( ${#_hb} > 0 )); then
			path=(${path:#/opt/homebrew/bin})
			path=(${path:#/opt/homebrew/sbin})
			local _idx=${path[(i)/usr/local/bin]}
			path=(${path[1,$((_idx - 1))]} $_hb ${path[$_idx,-1]})
		fi
	fi
	path=({$HOME/.local/bin,$HOME/bin}(N-/) $path)
	# The ccm CLI ships inside its tmux plugin (installed by tpm).
	path=($path $HOME/.config/tmux/plugins/tmux-ccm(N-/))

	# App bundle dirs go last, Docker at the very end so its bundled kubectl
	# loses to Homebrew's.
	local app
	for app in "/Applications/WezTerm.app/Contents/MacOS" \
		"/Applications/Pritunl.app/Contents/Resources" \
		"/Applications/OpenVPN Connect.app/Contents/MacOS" \
		"/Applications/Docker.app/Contents/Resources/bin"; do
		[[ -d "$app" ]] && path=(${path:#$app} "$app")
	done
}
_dotfiles_path

# 4. ripgrep config (dotfiles path first, then ~/.config)
RG_CONF="nvim/rg.conf"
if [[ -f "$HOME/dotfiles/$RG_CONF" ]]; then
	export RIPGREP_CONFIG_PATH="$HOME/dotfiles/$RG_CONF"
elif [[ -f "$HOME/.config/$RG_CONF" ]]; then
	export RIPGREP_CONFIG_PATH="$HOME/.config/$RG_CONF"
fi
