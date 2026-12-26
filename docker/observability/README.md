# Observability Stack (OTel + Prometheus + Loki + Grafana)

Deployed to `/home/drif/code/services/observability` on `nixos` by `modules/features/nixos-observability.nix`.

## Components

- **OpenTelemetry Collector (`otel-collector`)** — receives OTLP gRPC (`127.0.0.1:4317`) and HTTP (`127.0.0.1:4318`), scrapes native NixOS Prometheus exporters (`node` `:9100`, `zfs` `:9134`, `smartctl` `:9633`), probes 12 homelab HTTP endpoints every 30s (`httpcheck`), collects Docker container metrics (`docker_stats`), and tails Caddy access logs (`/var/log/caddy/*.log`) + Docker container JSON logs.
- **Prometheus (`prometheus`)** — stores metrics for 15 days via `--web.enable-otlp-receiver` with OTel resource attributes (`host.name`, `service.name`, `container.name`, `container.image.name`) promoted to labels.
- **Loki (`loki`)** — stores logs for 14 days (`336h`) via its native OTLP endpoint (`/otlp`).
- **Grafana (`grafana`)** — UI exposed at `http://grafana.local` (bound to `127.0.0.1:3000` behind Caddy) with Prometheus + Loki datasources and custom dashboards declaratively provisioned.

## Provisioned Dashboards

- **Homelab Services, Containers & Automation (OTel)** (`nixos-homelab-otel`) — `httpcheck` uptime & latency for all 12 services, per-container Docker CPU/RAM/network, and `rom-scanner` / `arr-import` metrics & logs.
- **ZFS & SMART Storage Health** (`nixos-zfs-smart`) — `kyogre` pool health/capacity/fragmentation + per-drive SMART temps, status, and raw error counters.
- **Caddy, Docker & Automation Logs (Loki)** (`nixos-logs`) — log volume and searchable live streams.
- **Node Exporter Full** (Grafana.com `1860`) — host CPU, RAM, load, disk I/O, network, and systemd units.

## Custom Script Instrumentation

`docker/media-stack/otel_emit.py` sends fail-open OTLP/HTTP JSON metrics and logs (using Python stdlib only) from:
- `docker/media-stack/rom-scanner.py` (`service.name=rom-scanner`)
- `docker/media-stack/arr-import.py` (`service.name=arr-import`)

Override or disable with `OTEL_EXPORTER_OTLP_ENDPOINT` (default `http://127.0.0.1:4318`) or `OTEL_SDK_DISABLED=true`.
