_: {
  flake.modules.darwin.vim =
    { pkgs, ... }:
    {
      environment.systemPackages = [
        ((pkgs.vim-full.override { }).customize {
          name = "vim";
          vimrcConfig.packages.myplugins = with pkgs.vimPlugins; {
            start = [
              vim-nix
              vim-lastplace
              ale
              coc-sh
              coc-yaml
            ];
            opt = [ ];
          };
          vimrcConfig.customRC = ''
            set nocompatible
            syntax on
            set nu rnu hlsearch belloff=all
            set mouse=a
            autocmd FileType yaml setlocal expandtab tabstop=2 shiftwidth=2 softtabstop autoindent
            autocmd FileType yaml setlocal indentkeys-=0#
            " autocmd FileType nix setlocal tabstop=2 shiftwidth=2
            filetype plugin indent on
          '';
        })
      ];
    };
}
