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
        environment.variables = {
          FZF_DEFAULT_COMMAND = "fd";
        };

        environment.systemPackages = with pkgs; [
          dnsutils
          fd
          fzf
          libxml2
          lshw
          mosh
          nixd
          nixfmt
          pv
          rclone
          shellcheck
          shfmt
          unzip
          wget
          whois
          yamlfmt
          zfs
        ];
      };
  };
}
