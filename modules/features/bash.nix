_: {
  flake.modules.nixos.bash = {
    programs = {
      starship = {
        enable = true;
        settings = builtins.fromTOML (builtins.readFile ../../starship.toml);
      };

      zoxide.enable = true;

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
  };
}
