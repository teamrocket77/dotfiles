_: {
  flake.modules.nixos.bash = {
    programs.bash = {
      completion.enable = true;
      shellAliases = {
        sudo = "sudo -E ";
        ll = "ls -l";
        check = "nixos-rebuild dry-activate --sudo --flake ~/.config/dotfiles#nixos";
        switch = "nixos-rebuild switch --sudo --flake ~/.config/dotfiles#nixos";
      };
    };
  };
}
