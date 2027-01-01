_: {
  flake.modules.nixos.observability =
    { pkgs, ... }:
    {
      # Native NixOS exporters scraped by the containerized OTel collector via
      # host.docker.internal. Keep them closed on LAN/Tailscale and allow only
      # Docker bridge interfaces.
      services.prometheus.exporters = {
        node = {
          enable = true;
          listenAddress = "0.0.0.0";
          port = 9100;
          openFirewall = false;
          enabledCollectors = [ "systemd" ];
        };
        zfs = {
          enable = true;
          listenAddress = "0.0.0.0";
          port = 9134;
          openFirewall = false;
        };
        smartctl = {
          enable = true;
          listenAddress = "0.0.0.0";
          port = 9633;
          openFirewall = false;
        };
      };

      networking.firewall.interfaces = {
        "docker0".allowedTCPPorts = [
          9100
          9134
          9633
        ];
        "br-+".allowedTCPPorts = [
          9100
          9134
          9633
        ];
      };

      systemd.services.observability = {
        description = "OpenTelemetry, Prometheus, Loki, and Grafana Docker Compose stack";
        after = [
          "docker.service"
          "network-online.target"
          "media-stack.service"
        ];
        wants = [
          "docker.service"
          "network-online.target"
          "media-stack.service"
        ];
        partOf = [ "docker.service" ];
        wantedBy = [ "multi-user.target" ];
        path = [
          pkgs.docker
          pkgs.docker-compose
          pkgs.coreutils
        ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = ''
          set -euo pipefail
          stack_dir="/home/drif/code/services/observability"

          install -d -m 0755 -o drif -g users \
            "$stack_dir" \
            "$stack_dir/grafana/provisioning/datasources" \
            "$stack_dir/grafana/provisioning/dashboards/json"

          install -m 0644 -o drif -g users ${../../docker/observability/docker-compose.yml} "$stack_dir/docker-compose.yml"
          install -m 0644 -o drif -g users ${../../docker/observability/otel-collector.yaml} "$stack_dir/otel-collector.yaml"
          install -m 0644 -o drif -g users ${../../docker/observability/prometheus.yml} "$stack_dir/prometheus.yml"
          install -m 0644 -o drif -g users ${../../docker/observability/loki.yaml} "$stack_dir/loki.yaml"
          install -m 0644 -o drif -g users ${../../docker/observability/grafana/provisioning/datasources/datasources.yaml} "$stack_dir/grafana/provisioning/datasources/datasources.yaml"
          install -m 0644 -o drif -g users ${../../docker/observability/grafana/provisioning/dashboards/dashboards.yaml} "$stack_dir/grafana/provisioning/dashboards/dashboards.yaml"
          install -m 0644 -o drif -g users ${../../docker/observability/grafana/provisioning/dashboards/json/nixos-homelab-otel.json} "$stack_dir/grafana/provisioning/dashboards/json/nixos-homelab-otel.json"
          install -m 0644 -o drif -g users ${../../docker/observability/grafana/provisioning/dashboards/json/nixos-zfs-smart.json} "$stack_dir/grafana/provisioning/dashboards/json/nixos-zfs-smart.json"
          install -m 0644 -o drif -g users ${../../docker/observability/grafana/provisioning/dashboards/json/nixos-logs.json} "$stack_dir/grafana/provisioning/dashboards/json/nixos-logs.json"
          install -m 0644 -o drif -g users ${../../docker/observability/grafana/provisioning/dashboards/json/nixos-system-resources.json} "$stack_dir/grafana/provisioning/dashboards/json/nixos-system-resources.json"
          install -m 0644 -o drif -g users ${../../docker/observability/grafana/provisioning/dashboards/json/nixos-crashes.json} "$stack_dir/grafana/provisioning/dashboards/json/nixos-crashes.json"

          docker-compose --project-directory "$stack_dir" up -d --remove-orphans
          docker restart otel-collector prometheus >/dev/null 2>&1 || true
        '';
      };

      systemd.services.crash-otel-shipper = {
        description = "Ship journald warnings/errors and Docker crash/restart telemetry to OTel";
        after = [
          "docker.service"
          "observability.service"
        ];
        wants = [
          "docker.service"
          "observability.service"
        ];
        partOf = [ "docker.service" ];
        wantedBy = [ "multi-user.target" ];
        path = [
          pkgs.docker
          pkgs.systemd
          pkgs.python3
        ];
        serviceConfig = {
          Restart = "always";
          RestartSec = "5s";
          ExecStart = "${pkgs.python3}/bin/python3 ${../../docker/observability/crash-otel-shipper.py}";
        };
      };
    };
}
