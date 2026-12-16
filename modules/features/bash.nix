_: {
  flake.modules.nixos.bash = {
    programs.bash = {
      completion.enable = true;
      shellAliases = {
        sudo = "sudo -E ";
        ll = "ls -l";
        check = "nh os switch -n";
        switch = "nh os switch";
      };
    };
  };
}
