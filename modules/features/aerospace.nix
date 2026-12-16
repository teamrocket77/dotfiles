{ inputs, ... }:
{
  flake.modules.darwin.aerospace = {
    nix-homebrew.taps = {
      "nikitabobko/homebrew-tap" = inputs.aerospace;
    };
    homebrew.casks = [
      { name = "nikitabobko/tap/aerospace"; }
    ];

    system.activationScripts.postActivation.text = ''
      cfg_dir="/Users/corvi/.config/aerospace"
      if [ -L "$cfg_dir" ]; then
        rm -f "$cfg_dir"
      fi
      install -d -m 0755 -o corvi -g staff "$cfg_dir"
      cp -f ${../../aerospace}/aerospace.rb "$cfg_dir/aerospace.rb"
      cp -f ${../../aerospace}/aerospace.toml.erb "$cfg_dir/aerospace.toml.erb"
      cp -f ${../../aerospace}/floating-border.sh "$cfg_dir/floating-border.sh"
      cp -f ${../../aerospace}/reload.sh "$cfg_dir/reload.sh"
      cp -f ${../../aerospace}/restore-layout.sh "$cfg_dir/restore-layout.sh"
      chmod 0755 "$cfg_dir/floating-border.sh" "$cfg_dir/reload.sh" "$cfg_dir/restore-layout.sh"
      chown -R corvi:staff "$cfg_dir"
      su -l corvi -c 'PATH="/opt/homebrew/bin:/usr/bin:/bin:$PATH" /usr/bin/ruby /Users/corvi/.config/aerospace/aerospace.rb'
      su -l corvi -c 'if /usr/bin/pgrep -qx AeroSpace; then /opt/homebrew/bin/aerospace reload-config || true; fi'
    '';
  };
}
