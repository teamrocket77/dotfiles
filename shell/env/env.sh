# Sourced by ~/.zshenv → runs for EVERY zsh: interactive, `zsh -c` (nvim :!,
# system()), scripts, cron. Keep it fast and side-effect-light: env vars, PATH,
# and cheap setup only. Anything interactive or subprocess-heavy (plugins, prompt,
# man/brew/xcrun) belongs in shell/rc/, sourced from .zshrc instead.

# 1. Core Environment
export XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
export GIT_CONFIG_SYSTEM="$XDG_CONFIG_HOME/gitconfig/gitconfig.toml"
export WEZTERM_CONFIG_DIR="$XDG_CONFIG_HOME/wezterm"
export HISTFILE="$HOME/.zsh_history"
export HISTSIZE=100000
export SAVEHIST=100000

# 2. Git Config Rendering
# Render the git config only when gitconfig.toml is missing or older than the
# .erb template (`-nt` is also true when the right-hand file doesn't exist).
# Changing NAME/EMAIL/SIGNINGKEY alone won't re-render: delete gitconfig.toml.
# Guarded on ruby too, so non-interactive shells/scripts don't error if ruby is
# absent (this file now runs for them as well).
if [[ -d "$XDG_CONFIG_HOME/gitconfig" ]]; then
    if (( $+commands[ruby] )) \
        && [[ -f "$XDG_CONFIG_HOME/gitconfig/render-config.rb" \
        && "$XDG_CONFIG_HOME/gitconfig/config.toml.erb" -nt "$XDG_CONFIG_HOME/gitconfig/gitconfig.toml" ]]; then
        ruby "$XDG_CONFIG_HOME/gitconfig/render-config.rb"
    fi
fi

# 3. Source personal overrides early
[[ -f ~/personal.sh ]] && source ~/personal.sh

# 4. PATH Management (Defensive style)
# In .zshenv on purpose: non-interactive shells (nvim :!, scripts) must resolve
# the same binaries as interactive ones — otherwise a function found here can't
# find the app it shells out to.
typeset -U path # zsh trick: keep PATH free of duplicate entries automatically

# A function so rc (work-init.sh / nix.zsh) can re-run it: for login shells,
# /etc/zprofile's path_helper moves the system dirs back in front after .zshenv.
_dotfiles_path() {
	# Homebrew first so user bins land ahead of it. Login shells also get it from
	# ~/.zprofile's `brew shellenv`; Nix machines keep their own order.
	[[ -z "$NIX_PROFILES" ]] && path=(/opt/homebrew/{bin,sbin}(N-/) $path)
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

# 5. ripgrep config (dotfiles path first, then ~/.config)
RG_CONF="nvim/rg.conf"
if [[ -f "$HOME/dotfiles/$RG_CONF" ]]; then
	export RIPGREP_CONFIG_PATH="$HOME/dotfiles/$RG_CONF"
elif [[ -f "$HOME/.config/$RG_CONF" ]]; then
	export RIPGREP_CONFIG_PATH="$HOME/.config/$RG_CONF"
fi
