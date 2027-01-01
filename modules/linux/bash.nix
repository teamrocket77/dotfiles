_: {
  flake.modules.nixos.bash =
    { config, lib, ... }:
    {
      programs = {
        starship = {
          enable = true;
          settings = builtins.fromTOML (builtins.readFile ../../starship.toml);
        };

        zoxide = {
          enable = true;
          # NixOS's programs.zoxide appends to programs.bash.interactiveShellInit,
          # which runs *before* programs.bash.promptInit (where Starship wraps
          # PROMPT_COMMAND), triggering zoxide's _ZO_DOCTOR warning. Initialize
          # zoxide at the end of /etc/bashrc instead so __zoxide_hook stays in
          # PROMPT_COMMAND.
          enableBashIntegration = false;
        };

        fzf = {
          keybindings = true;
          fuzzyCompletion = true;
        };

        bash = {
          completion.enable = true;
          shellAliases = {
            sudo = "sudo -E ";
            g = "git";
            "..." = "cd ..";
            ll = "ls -al";
            lsd = "ls -d */";
            gitnoe = "git commit --amend --no-edit";
            dcb = "docker compose down && docker compose build";
            dcu = "docker compose up";
            tnew = "tmux new-session -s init";
            check = "nh os switch -n";
            switch = "nh os switch";
          };
          interactiveShellInit = ''
            HISTSIZE=100000
            HISTFILESIZE=100000
            HISTCONTROL=ignoreboth:erasedups
            shopt -s histappend globstar autocd
          '';
        };
      };

      environment.interactiveShellInit = lib.mkAfter ''
        if [ -n "''${BASH_VERSION:-}" ]; then
          eval "$(${lib.getExe config.programs.zoxide.package} init bash)"
        fi
      '';
    };
}
