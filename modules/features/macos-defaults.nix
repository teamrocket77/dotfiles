{ inputs, ... }:
{
  flake.modules.darwin.macos-defaults = {
    documentation = {
      enable = true;
      man.enable = true;
    };

    security.pam.services.sudo_local = {
      enable = true;
      touchIdAuth = true;
      reattach = true;
    };

    system = {
      configurationRevision = inputs.self.rev or inputs.self.dirtyRev or null;
      stateVersion = 6;
    };
  };
}
