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

  flake.modules.nixos.vim =
    { pkgs, ... }:
    {
      environment.systemPackages = [
        ((pkgs.vim-full.override { }).customize {
          vimrcConfig.packages.plugins = with pkgs.vimPlugins; {
            start = [
              vim-nix
              vim-nixhash
              vim-addon-nix
              YouCompleteMe
              jedi-vim
              undotree
              vim-fugitive
              fzf-vim
              ale
            ];
            opt = [ ];
          };
          vimrcConfig.customRC = ''
            set rnu nu hlsearch spell
            syntax on
            set belloff=all
            set vb t_vb=
            set noerrorbells
            set expandtab
            set shiftwidth=2 softtabstop=2
            set path+=**
            function! XMLFormat()
              let l:curview = winsaveview()
              undojoin
              silent! %!xmllint --format
              call winrestview(l:curview)
            endfunction

            function! NixFormat()
              let l:curview = winsaveview()
              undojoin
              silent! %!nixfmt
              call winrestview(l:curview)
            endfunction

            aug NixFmt
              au!
              au BufWritePre *.nix silent! NixFormat()
            aug end
            aug XMLFmt
              au!
              au BufWritePre *.xml silent! XMLFormat()
            aug end

            let g:ale_fix_on_save = 1
            let g:ale_set_highlights = 1
            let g:ale_sign_column_always = 1
            let g:ale_completion_enabled = 1
            let g:ale_completion_enabled_auto_import = 1
            set omnifunc=ale#completion#OmniFunc

            let g:ale_linters = {
            \   'xml': ['xmllint'],
            \}

            let g:ale_fixers = {
            \   'nix': ['nixfmt'],
            \   'xml': ['xmllint'],
            \}

            call ale#linter#Define('nix', {
            \   'name': 'nixd',
            \   'lsp': 'stdio',
            \   'executable': 'nixd',
            \   'command': {server -> 'nixd'},
            \   'project_root': {bufnr -> getcwd()},
            \})
            let g:ale_lsp_settings = {
            \   'nixd': {
            \     'config': {
            \       'nixpkgs': { 'expr': 'import <nixpkgs> {}' },
            \       'options': {
            \         'nixos': { 'expr': '(import <nixpkgs/nixos> { configuration = {} }).options'}
            \       }
            \     }
            \   }
            \ }

            nmap <silent> [d <Plug>(ale_previous_wrap)
            nmap <silent> ]d <Plug>(ale_next_wrap)
          '';
        })
      ];
    };
}
