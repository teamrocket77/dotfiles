_: {
  flake.modules.nixos.media-host =
    { pkgs, ... }:
    {
      # Keep host UID/GID 993:993 aligned with PUID/PGID in docker/media-stack/docker-compose.yml
      # so containers share permissions on /kyogre without remapping ownership.
      users = {
        groups.sys_user = {
          gid = 993;
        };

        users.jellyfin = {
          name = "jellyfin";
          isSystemUser = true;
          uid = 993;
          group = "sys_user";
        };
      };

      virtualisation.docker = {
        enable = true;
        daemon.settings = {
          features.cdi = true;
        };
      };

      systemd.services.media-stack = {
        description = "Media stack Docker Compose services";
        after = [
          "docker.service"
          "network-online.target"
          "zfs-mount.service"
        ];
        wants = [
          "docker.service"
          "network-online.target"
          "zfs-mount.service"
        ];
        wantedBy = [ "multi-user.target" ];
        path = [
          pkgs.docker
          pkgs.docker-compose
          pkgs.coreutils
          pkgs.gnugrep
        ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = ''
          set -euo pipefail
          stack_dir="/home/drif/code/torrenting/media-stack"
          mkdir -p "$stack_dir/config/recyclarr"
          install -d -m 0755 -o 993 -g 993 "$stack_dir/config/romarr"
          install -d -m 0775 -o 993 -g 993 /kyogre/roms
          install -m 0644 -o drif -g users ${../../docker/media-stack/docker-compose.yml} "$stack_dir/docker-compose.yml"
          install -m 0644 -o drif -g users ${../../docker/media-stack/recyclarr.yml} "$stack_dir/recyclarr.yml"

          if [ -f "$stack_dir/config/radarr/config.xml" ] && [ -f "$stack_dir/config/sonarr/config.xml" ]; then
            rkey=$(grep -oP '(?<=<ApiKey>)[^<]+' "$stack_dir/config/radarr/config.xml")
            skey=$(grep -oP '(?<=<ApiKey>)[^<]+' "$stack_dir/config/sonarr/config.xml")
            printf 'radarr_api_key: %s\nsonarr_api_key: %s\n' "$rkey" "$skey" > "$stack_dir/config/recyclarr/secrets.yml"
            chmod 600 "$stack_dir/config/recyclarr/secrets.yml"
            chown -R 993:993 "$stack_dir/config/recyclarr"
          fi

          docker-compose --project-directory "$stack_dir" up -d --remove-orphans
        '';
      };
    };
}
