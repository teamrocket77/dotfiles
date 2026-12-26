_: {
  flake.modules.nixos.homepage =
    { pkgs, ... }:
    {
      systemd.services.homepage = {
        description = "Homepage dashboard and Dozzle log viewer Docker Compose stack";
        after = [
          "docker.service"
          "network-online.target"
          "media-stack.service"
        ];
        wants = [
          "docker.service"
          "network-online.target"
        ];
        wantedBy = [ "multi-user.target" ];
        path = [
          pkgs.docker
          pkgs.docker-compose
          pkgs.coreutils
          pkgs.python3
        ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = ''
          set -euo pipefail
          stack_dir="/home/drif/code/services/homepage"
          media_cfg="/home/drif/code/torrenting/media-stack/config"

          install -d -m 0755 -o drif -g users "$stack_dir" "$stack_dir/config" "$stack_dir/images"
          install -m 0644 -o drif -g users ${../../docker/homepage/docker-compose.yml} "$stack_dir/docker-compose.yml"
          install -m 0644 -o drif -g users ${../../docker/homepage/images/bg.svg} "$stack_dir/images/bg.svg"
          install -m 0644 -o drif -g users ${../../docker/homepage/config/settings.yaml} "$stack_dir/config/settings.yaml"
          install -m 0644 -o drif -g users ${../../docker/homepage/config/widgets.yaml} "$stack_dir/config/widgets.yaml"
          install -m 0644 -o drif -g users ${../../docker/homepage/config/docker.yaml} "$stack_dir/config/docker.yaml"
          install -m 0644 -o drif -g users ${../../docker/homepage/config/services.yaml} "$stack_dir/config/services.yaml"
          install -m 0644 -o drif -g users ${../../docker/homepage/config/bookmarks.yaml} "$stack_dir/config/bookmarks.yaml"
          install -m 0644 -o drif -g users ${../../docker/homepage/config/custom.css} "$stack_dir/config/custom.css"
          install -m 0644 -o drif -g users ${../../docker/homepage/config/custom.js} "$stack_dir/config/custom.js"

          python3 - "$media_cfg" "$stack_dir/.env" <<'PY'
          import json, re, sys
          from pathlib import Path

          media_cfg = Path(sys.argv[1])
          env_out = Path(sys.argv[2])
          env: dict[str, str] = {}

          for app, var in (
              ("sonarr", "HOMEPAGE_VAR_SONARR_API_KEY"),
              ("radarr", "HOMEPAGE_VAR_RADARR_API_KEY"),
              ("lidarr", "HOMEPAGE_VAR_LIDARR_API_KEY"),
              ("prowlarr", "HOMEPAGE_VAR_PROWLARR_API_KEY"),
          ):
              xml = media_cfg / app / "config.xml"
              if xml.is_file():
                  m = re.search(r"<ApiKey>([^<]+)</ApiKey>", xml.read_text(encoding="utf-8"))
                  if m:
                      env[var] = m.group(1).strip()

          bazarr_cfg = media_cfg / "bazarr" / "config" / "config.yaml"
          if bazarr_cfg.is_file():
              m = re.search(r"^\s*apikey:\s*(\S+)", bazarr_cfg.read_text(encoding="utf-8"), re.MULTILINE)
              if m:
                  env["HOMEPAGE_VAR_BAZARR_API_KEY"] = m.group(1).strip("'\"")

          seerr_cfg = media_cfg / "seerr" / "settings.json"
          if seerr_cfg.is_file():
              data = json.loads(seerr_cfg.read_text(encoding="utf-8"))
              jf_key = str((data.get("jellyfin") or {}).get("apiKey") or "").strip()
              seerr_key = str((data.get("main") or {}).get("apiKey") or "").strip()
              if jf_key:
                  env["HOMEPAGE_VAR_JELLYFIN_API_KEY"] = jf_key
              if seerr_key:
                  env["HOMEPAGE_VAR_SEERR_API_KEY"] = seerr_key

          lines = [f"{k}={v}" for k, v in sorted(env.items())]
          env_out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
          PY
          chmod 600 "$stack_dir/.env"
          chown drif:users "$stack_dir/.env"

          docker-compose --project-directory "$stack_dir" up -d --remove-orphans
          docker restart homepage >/dev/null 2>&1 || true
        '';
      };
    };
}
