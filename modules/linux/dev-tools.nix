_: {
  flake.modules.nixos.dev-tools =
    { pkgs, ... }:
    {
      programs.direnv = {
        enable = true;
        nix-direnv.enable = true;
      };

      environment.variables = {
        FZF_DEFAULT_COMMAND = "fd";
        FZF_DEFAULT_OPTS = "--layout=reverse --height=45% --border=rounded --cycle --multi";
      };

      environment.systemPackages = with pkgs; [
        bat
        dnsutils
        fd
        fzf
        gh
        jq
        libxml2
        lshw
        mosh
        nixd
        nixfmt
        pv
        rclone
        ripgrep
        shellcheck
        shfmt
        tree
        unzip
        wget
        whois
        yamlfmt
        zfs
      ];
    };
}
