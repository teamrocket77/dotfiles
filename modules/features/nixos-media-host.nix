_: {
  flake.modules.nixos.media-host = {
    # Keep host UID/GID 993:993 aligned with PUID/PGID in docker/media-stack/docker-compose.yml
    # so containers share permissions on /kyogre without remapping ownership.
    users.groups.sys_user = {
      gid = 993;
    };

    users.users.jellyfin = {
      name = "jellyfin";
      isSystemUser = true;
      uid = 993;
      group = "sys_user";
    };

    virtualisation.docker = {
      enable = true;
      daemon.settings = {
        features.cdi = true;
      };
    };
  };
}
