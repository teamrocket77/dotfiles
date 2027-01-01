_: {
  flake.modules.nixos.homarr =
    { pkgs, ... }:
    {
      systemd.services.homarr = {
        description = "Homarr dashboard and Dozzle log viewer Docker Compose stack";
        after = [
          "docker.service"
          "network-online.target"
          "media-stack.service"
          "observability.service"
        ];
        wants = [
          "docker.service"
          "network-online.target"
          "media-stack.service"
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
          stack_dir="/home/drif/code/services/homarr"

          install -d -m 0755 -o drif -g users "$stack_dir" "$stack_dir/appdata"
          install -m 0644 -o drif -g users ${../../docker/homarr/docker-compose.yml} "$stack_dir/docker-compose.yml"

          if [ ! -f "$stack_dir/.env" ] || ! grep -q '^SECRET_ENCRYPTION_KEY=' "$stack_dir/.env"; then
            key=$(openssl rand -hex 32)
            printf 'SECRET_ENCRYPTION_KEY=%s\n' "$key" >> "$stack_dir/.env"
          fi
          chmod 600 "$stack_dir/.env"
          chown drif:users "$stack_dir/.env"

          docker-compose --project-directory "$stack_dir" up -d --remove-orphans
        '';
      };
    };
}
