_: {
  flake.modules.nixos.terminals =
    { pkgs, ... }:
    {
      environment.systemPackages = with pkgs; [
        wezterm
        ghostty.terminfo
      ];
    };
}
