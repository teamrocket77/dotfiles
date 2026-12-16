_: {
  flake.modules = {
    darwin.dev-tools =
      { pkgs, ... }:
      {
        environment.systemPackages = with pkgs; [
          anki-bin
          bash
          bat
          cargo
          clang-tools
          fluxcd
          gnupg
          groff
          halloy
          man-pages
          nixd
          nixos-rebuild
          nixfmt
          nixfmt-tree
          nodejs_24
          obsidian
          pv
          rclone
          ripgrep
          rustc
          tenv
          tree
          tree-sitter
          utm
          zoxide
          zsh
        ];

        programs.gnupg.agent = {
          enable = true;
          enableSSHSupport = false;
        };
      };

    homeManager.dev-tools =
      { lib, pkgs, ... }:
      {
        programs.direnv = {
          enable = true;
          nix-direnv.enable = true;
        };
        programs.pandoc.enable = true;

        home.packages =
          with pkgs;
          [
            awscli2
            bzip2
            fzf
            gcc
            gnumake
            k9s
            libffi
            openssl
            readline
            uv
            wget
            zlib
          ]
          ++ lib.optionals pkgs.stdenv.isDarwin [
            cocoapods
          ];
      };

    nixos.dev-tools =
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
  };
}
