_: {
  flake.modules = {
    darwin.tmux =
      { pkgs, ... }:
      {
        environment.systemPackages = [ pkgs.tmux ];
        programs.tmux = {
          enable = true;
          enableVim = true;
          extraConfig = ''
            source-file ~/.config/tmux/tmux.conf
          '';
        };
      };

    nixos.tmux =
      { pkgs, ... }:
      {
        environment.systemPackages = with pkgs; [
          tmuxPlugins.yank
          tmuxPlugins.resurrect
        ];
        programs.tmux = {
          enable = true;
          historyLimit = 10000;
          extraConfig = ''
            set -g allow-passthrough on
            set -g prefix C-a
            set -g repeat-time 300
            unbind C-b
            bind-key C-a send-prefix

            setw -g mode-keys vi
            bind -T copy-mode-vi v send -X begin-selection
            bind -T copy-mode-vi y send -X copy-pipe-and-cancel

            set-option -s set-clipboard on
            set -sg escape-time 10
            unbind %
            unbind '"'
            unbind h
            unbind j
            unbind k
            unbind l
            bind -r h select-pane -L
            bind -r j select-pane -D
            bind -r k select-pane -U
            bind -r l select-pane -R
            bind -r n next-window
            bind -r p previous-window
            bind | split-window -h -c "#{pane_current_path}"
            bind - split-window -v -c "#{pane_current_path}"
            bind c new-window -c "#{pane_current_path}"

            is_vim="ps -o state= -o comm= -t '#{pane_tty}' | grep -iqE '^[^TXZ ]+ +(\\S+\\/)?\\.?g?(view|n?vim?x?)(diff)?(-wrapped)?$'"
            bind-key -n 'C-h' if-shell "$is_vim" 'send-keys C-h' 'select-pane -L'
            bind-key -n 'C-j' if-shell "$is_vim" 'send-keys C-j' 'select-pane -D'
            bind-key -n 'C-k' if-shell "$is_vim" 'send-keys C-k' 'select-pane -U'
            bind-key -n 'C-l' if-shell "$is_vim" 'send-keys C-l' 'select-pane -R'
            bind-key -n 'C-\' if-shell "$is_vim" 'send-keys C-\\' 'select-pane -l'
            bind-key -n 'C-Space' if-shell "$is_vim" 'send-keys C-Space' 'select-pane -t:.+'
            bind-key -T copy-mode-vi 'C-h' select-pane -L
            bind-key -T copy-mode-vi 'C-j' select-pane -D
            bind-key -T copy-mode-vi 'C-k' select-pane -U
            bind-key -T copy-mode-vi 'C-l' select-pane -R
            bind-key -T copy-mode-vi 'C-\' select-pane -l
            bind-key -T copy-mode-vi 'C-Space' select-pane -t:.+
          '';
        };
      };

    homeManager.tmux =
      { config, ... }:
      {
        xdg.configFile."tmux" = {
          source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/tmux";
          recursive = true;
        };
      };
  };
}
