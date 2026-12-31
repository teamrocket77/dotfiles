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
        autoPrune = {
          enable = true;
          dates = "weekly";
          flags = [
            "--all"
            "--filter=until=168h"
          ];
        };
        daemon.settings = {
          features.cdi = true;
          log-driver = "json-file";
          log-opts = {
            max-size = "25m";
            max-file = "3";
          };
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
        (pkgs.writeShellApplication {
          name = "tunarr-sync";
          runtimeInputs = [ (pkgs.python3.withPackages (ps: [ ps.pyyaml ])) ];
          text = ''
            exec python3 ${mediaStackSrc}/tunarr-sync.py --config ${mediaStackSrc}/tunarr-channels.yaml "$@"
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
              mkdir -p "$stack_dir/config/recyclarr" "$stack_dir/config/tunarr"
              install -d -m 0755 -o 993 -g 993 \
                "$stack_dir/config/romarr" \
                "$stack_dir/config/suggestarr" \
                "$stack_dir/config/notifiarr" \
                "$stack_dir/config/slskd" \
                "$stack_dir/config/soularr" \
                "$stack_dir/config/tdarr/server" \
                "$stack_dir/config/tdarr/configs" \
                "$stack_dir/config/tdarr/logs" \
                "$stack_dir/config/tdarr/cache"
              install -d -m 0775 -o 993 -g 993 /kyogre/roms /kyogre/downloads/slskd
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

              if [ ! -f "$stack_dir/config/soularr/config.ini" ]; then
                lkey=""
                if [ -f "$stack_dir/config/lidarr/config.xml" ]; then
                  lkey=$(grep -oP '(?<=<ApiKey>)[^<]+' "$stack_dir/config/lidarr/config.xml" || true)
                fi
                slskd_key=""
                if [ -f "$stack_dir/slskd.env" ]; then
                  slskd_key=$(grep -oP '(?<=^SLSKD_API_KEY=).*' "$stack_dir/slskd.env" | tr -d '"' || true)
                fi
                cat > "$stack_dir/config/soularr/config.ini" <<EOF
              [Lidarr]
              api_key = $lkey
              host_url = http://lidarr:8686
              download_dir = /kyogre/downloads/slskd
              disable_sync = False

              [Slskd]
              api_key = $slskd_key
              host_url = http://slskd:5030
              url_base = /
              download_dir = /kyogre/downloads/slskd
              delete_searches = False
              stalled_timeout = 3600
              remote_queue_timeout = 300
              request_timeout = 60

              [Release Settings]
              use_selected_lidarr_release = False
              use_most_common_tracknum = True
              allow_multi_disc = True
              accepted_countries = Europe,Japan,United Kingdom,United States,[Worldwide],Australia,Canada
              skip_region_check = False
              accepted_formats = CD,Digital Media,Vinyl

              [Search Settings]
              search_timeout = 5000
              maximum_peer_queue = 50
              minimum_peer_upload_speed = 0
              minimum_filename_match_ratio = 0.8
              minimum_search_interval = 5
              search_retry_wait_hours = 0
              allowed_filetypes = flac 24/192,flac 16/44.1,flac,mp3 320,mp3
              ignored_users =
              album_prepend_artist = False
              search_type = incrementing_page
              number_of_albums_to_grab = 10
              title_blacklist =
              search_blacklist =
              search_source = missing
              failed_import_denylist = True
              ignore_failed_users = False
              failed_user_ignore_hours = 168

              [Download Settings]
              download_filtering = True
              use_extension_whitelist = False
              extensions_whitelist = lrc,nfo,txt
              rename_download_folders = True

              [Logging]
              level = INFO
              format = [%(levelname)s|%(module)s|L%(lineno)d] %(asctime)s: %(message)s
              datefmt = %Y-%m-%dT%H:%M:%S%z
              log_to_file = True
              log_file = soularr.log
              max_bytes = 1048576
              backup_count = 3
              EOF
                chmod 600 "$stack_dir/config/soularr/config.ini"
                chown 993:993 "$stack_dir/config/soularr/config.ini"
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
            description = "Sync kids tags and auto-replace Jellyfin broken-tagged media via Sonarr/Radarr";
            after = [
              "docker.service"
              "media-stack.service"
            ];
            wants = [
              "docker.service"
            ];
            serviceConfig = {
              Type = "oneshot";
              ExecStart = "${pkgs.python3}/bin/python3 ${mediaStackSrc}/arr-import.py --sync-jellyfin-tags --replace-broken --sync-tags kids,toddler,anime,family-night,mature,adult-animation,crime-tv,scifi-tv,sitcom,action-movies,scifi-movies,horror,throwback-movies --tag-rules-file ${mediaStackSrc}/jellyfin-tag-rules.json --apply";
            };
          };

          tunarr-sync = {
            description = "Declaratively sync Tunarr channels from YAML + Jellyfin tags";
            after = [
              "docker.service"
              "media-stack.service"
            ];
            wants = [
              "docker.service"
            ];
            serviceConfig = {
              Type = "oneshot";
              ExecStart = "${
                pkgs.python3.withPackages (ps: [ ps.pyyaml ])
              }/bin/python3 ${mediaStackSrc}/tunarr-sync.py --config ${mediaStackSrc}/tunarr-channels.yaml --apply";
            };
          };

          homelab-discord-bot = {
            description = "Interactive Discord bot for Tdarr health-check alerts and homelab control";
            after = [
              "network-online.target"
              "docker.service"
              "media-stack.service"
            ];
            wants = [
              "network-online.target"
              "docker.service"
            ];
            wantedBy = [ "multi-user.target" ];
            path = [
              pkgs.docker
              pkgs.smartmontools
              pkgs.zfs
            ];
            serviceConfig = {
              Restart = "always";
              RestartSec = "10s";
              StateDirectory = "homelab-discord-bot";
              EnvironmentFile = "/home/drif/code/torrenting/media-stack/discord-bot.env";
              ExecStart = "${
                pkgs.python3.withPackages (ps: [ ps.discordpy ])
              }/bin/python3 ${mediaStackSrc}/homelab-discord-bot.py";
            };
          };
        };

        timers = {
          rom-scanner = {
            description = "Off-hours ClamAV + VirusTotal scan of /kyogre/roms (12 AM - 5 PM)";
            wantedBy = [ "timers.target" ];
            timerConfig = {
              OnCalendar = "00..16:00/30";
              Persistent = false;
            };
          };

          arr-stalled-prune = {
            description = "Off-hours stalled torrent stop/tag + Sonarr/Radarr blocklist & re-search (12 AM - 5 PM)";
            wantedBy = [ "timers.target" ];
            timerConfig = {
              OnCalendar = "00..16:00/30";
              Persistent = false;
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

          tunarr-sync = {
            description = "Nightly 4 AM declarative Tunarr channel sync from Jellyfin tags";
            wantedBy = [ "timers.target" ];
            timerConfig = {
              OnCalendar = "*-*-* 04:00:00";
              Persistent = false;
            };
          };
        };
      };
    };
}
