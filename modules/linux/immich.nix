_: {
  flake.modules.nixos.immich =
    { pkgs, ... }:
    {
      systemd.services = {
        immich = {
          description = "Immich self-hosted photo and video backup Docker Compose stack";
          after = [
            "docker.service"
            "network-online.target"
            "zfs-mount.service"
            "observability.service"
          ];
          wants = [
            "docker.service"
            "network-online.target"
            "zfs-mount.service"
            "observability.service"
          ];
          partOf = [ "docker.service" ];
          wantedBy = [ "multi-user.target" ];
          path = [
            pkgs.docker
            pkgs.docker-compose
            pkgs.coreutils
            pkgs.gnugrep
            pkgs.openssl
          ];
          serviceConfig = {
            Type = "oneshot";
            RemainAfterExit = true;
          };
          script = ''
            set -euo pipefail
            stack_dir="/home/drif/code/services/immich"

            install -d -m 0755 -o drif -g users \
              "$stack_dir" \
              "$stack_dir/cache" \
              "$stack_dir/postgres" \
              /kyogre/immich

            install -m 0644 -o drif -g users ${../../docker/immich/docker-compose.yml} "$stack_dir/docker-compose.yml"

            if [ ! -f "$stack_dir/.env" ] || ! grep -q '^DB_PASSWORD=' "$stack_dir/.env"; then
              db_pass=$(openssl rand -hex 32)
              printf '%s\n' \
                "TZ=America/Los_Angeles" \
                "UPLOAD_LOCATION=/kyogre/immich" \
                "DB_DATA_LOCATION=./postgres" \
                "DB_HOSTNAME=database" \
                "REDIS_HOSTNAME=redis" \
                "DB_USERNAME=postgres" \
                "DB_DATABASE_NAME=immich" \
                "DB_PASSWORD=$db_pass" \
                > "$stack_dir/.env"
            fi
            chmod 600 "$stack_dir/.env"
            chown drif:users "$stack_dir/.env"

            docker-compose --project-directory "$stack_dir" up -d --remove-orphans
          '';
        };

        immich-tailscale-serve = {
          description = "Expose Immich over HTTPS on Tailscale Serve (port 2283)";
          after = [
            "tailscaled.service"
            "immich.service"
          ];
          wants = [
            "tailscaled.service"
            "immich.service"
          ];
          wantedBy = [ "multi-user.target" ];
          serviceConfig = {
            Type = "oneshot";
            RemainAfterExit = true;
          };
          script = ''
            set -euo pipefail
            ${pkgs.tailscale}/bin/tailscale serve --bg --https=2283 http://127.0.0.1:2283
          '';
        };
      };
    };
}
