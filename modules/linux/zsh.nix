_: {
  flake.modules.nixos.zsh = {
    programs.zsh = {
      enable = true;
      enableCompletion = true;
      enableLsColors = true;
      shellInit = "";
      shellAliases = {
        ll = "ls -l";
        check = "nh os switch -n";
        switch = "nh os switch";
      };
      histSize = 10000;
      histFile = "$HOME/.zsh_history";
    };
  };
}
