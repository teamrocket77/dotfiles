# Interactive-only: man colorization + zsh run-help. This file forks
# `brew --prefix` and `xcrun` at startup, so it stays out of .zshenv to keep
# non-interactive shells (nvim :!, scripts) fast.

# Man pages are the one thing that pages (PAGER=cat elsewhere): bat
# highlights, ov pages. col -bx strips groff's overstrike bold/underline.
export MANPAGER="sh -c 'col -bx | bat -l man -p --paging=always --pager=ov'"
export LESS="-R"
export GROFF_NO_SGR=1
export manroffopt="-c"

# Hybrid setup: prefer the SDK man dir and Homebrew's zsh help.
XCRUN_MAN="$(xcrun --show-sdk-path 2>/dev/null)/usr/share/man"
BREW_PREFIX="$(brew --prefix 2>/dev/null)"

if [[ -f "$BREW_PREFIX/bin/zsh" && -f "$BREW_PREFIX/share/zsh/help" || -f "$BREW_PREFIX/share/zsh/helpfiles" ]]; then
	export HELPDIR="$BREW_PREFIX/share/zsh/help"
fi

# Could also be set via home-manager / nix-darwin.
if [[ -n "$HELPDIR" ]]; then
	autoload -Uz run-help
	autoload -Uz run-help-git
	autoload -Uz run-help-zsh
fi

if [[ -d "$XCRUN_MAN" ]]; then
	export MANPATH="$XCRUN_MAN:$MANPATH"
fi

alias make-what-is='sudo /usr/libexec/makewhatis $(manpath | tr ":" " ")'
alias help="run-help"
