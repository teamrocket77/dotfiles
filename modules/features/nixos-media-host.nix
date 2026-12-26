_: {
  flake.modules.nixos.media-host =
    { pkgs, ... }:
    let
      mediaStackSrc = ../../docker/media-stack;
    in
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

      environment.systemPackages = [
        (pkgs.writeShellApplication {
          name = "arr-import";
          runtimeInputs = [ pkgs.python3 ];
          text = ''
            exec python3 ${mediaStackSrc}/arr-import.py --tag-rules-file ${mediaStackSrc}/jellyfin-tag-rules.json "$@"
          '';
        })
        (pkgs.writeShellApplication {
          name = "qb-configure";
          runtimeInputs = [ pkgs.python3 ];
          text = ''
            exec python3 ${mediaStackSrc}/qb-configure.py --prefs-file ${mediaStackSrc}/qbittorrent-prefs.json "$@"
          '';
        })
      ];

      services.nfs.server = {
        enable = true;
        mountdPort = 20048;
        # Restrict NFS to LAN and owned Tailscale devices (vice: 100.126.192.67)
        # so shared external Tailscale nodes cannot mount /kyogre/roms.
        exports = ''
          /kyogre/roms 192.168.0.0/16(rw,fsid=1,sync,no_subtree_check,insecure,all_squash,anonuid=993,anongid=993) 100.126.192.67/32(rw,fsid=1,sync,no_subtree_check,insecure,all_squash,anonuid=993,anongid=993)
        '';
      };

      systemd = {
        services = {
          nfs-server = {
            after = [ "zfs-mount.service" ];
            wants = [ "zfs-mount.service" ];
          };

          media-stack = {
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
              install -d -m 0755 -o drif -g users /home/drif/code/torrenting/wg-bitorrent/gluetun/auth
              install -m 0644 -o drif -g users ${../../docker/media-stack/gluetun-auth.toml} /home/drif/code/torrenting/wg-bitorrent/gluetun/auth/config.toml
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

          rom-scanner = {
            description = "Scan /kyogre/roms with ClamAV and VirusTotal";
            after = [
              "docker.service"
              "media-stack.service"
              "zfs-mount.service"
            ];
            wants = [
              "docker.service"
              "zfs-mount.service"
            ];
            path = [
              pkgs.docker
              pkgs.python3
            ];
            serviceConfig = {
              Type = "oneshot";
              StateDirectory = "rom-scanner";
              EnvironmentFile = "-/home/drif/code/torrenting/media-stack/romarr.env";
              ExecStart = "${pkgs.python3}/bin/python3 ${mediaStackSrc}/rom-scanner.py";
            };
          };

          arr-stalled-prune = {
            description = "Stop & tag dead stalled torrents in qBittorrent and blocklist/re-search in Sonarr/Radarr";
            after = [
              "docker.service"
              "media-stack.service"
            ];
            wants = [
              "docker.service"
            ];
            serviceConfig = {
              Type = "oneshot";
              ExecStart = "${pkgs.python3}/bin/python3 ${mediaStackSrc}/arr-import.py --prune-stalled --stalled-minutes 60 --apply";
            };
          };

          jellyfin-tag-sync = {
            description = "Sync kids tags from qBittorrent and Sonarr/Radarr into Jellyfin";
            after = [
              "docker.service"
              "media-stack.service"
            ];
            wants = [
              "docker.service"
            ];
            serviceConfig = {
              Type = "oneshot";
              ExecStart = "${pkgs.python3}/bin/python3 ${mediaStackSrc}/arr-import.py --sync-jellyfin-tags --sync-tags kids,toddler,anime,family-night,mature --tag-rules-file ${mediaStackSrc}/jellyfin-tag-rules.json --apply";
            };
          };
        };

        timers = {
          rom-scanner = {
            description = "Periodic ClamAV + VirusTotal scan of /kyogre/roms";
            wantedBy = [ "timers.target" ];
            timerConfig = {
              OnBootSec = "5m";
              OnUnitActiveSec = "30m";
              Persistent = true;
            };
          };

          arr-stalled-prune = {
            description = "Periodic stalled torrent stop/tag + Sonarr/Radarr blocklist & re-search";
            wantedBy = [ "timers.target" ];
            timerConfig = {
              OnBootSec = "10m";
              OnUnitActiveSec = "30m";
              Persistent = true;
            };
          };

          jellyfin-tag-sync = {
            description = "Periodic sync of kids tags from qBittorrent/Sonarr/Radarr to Jellyfin";
            wantedBy = [ "timers.target" ];
            timerConfig = {
              OnBootSec = "10m";
              OnUnitActiveSec = "15m";
              Persistent = true;
            };
          };
        };
      };
    };
}
