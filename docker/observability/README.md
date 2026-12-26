# Observability Stack (OTel + Prometheus + Loki + Grafana)

Deployed to `/home/drif/code/services/observability` on `nixos` by `modules/features/nixos-observability.nix`.

## Components

- **OpenTelemetry Collector (`otel-collector`)** — receives OTLP gRPC (`:4317`) and HTTP (`:4318`), scrapes native NixOS Prometheus exporters (`node` `:9100`, `zfs` `:9134`, `smartctl` `:9633`), collects Docker container metrics (`docker_stats`), and tails Caddy access logs (`/var/log/caddy/*.log`) + Docker container JSON logs.
- **Prometheus (`prometheus`)** — stores metrics for 15 days via its native OTLP receiver (`--web.enable-otlp-receiver`).
- **Loki (`loki`)** — stores logs for 14 days (`336h`) via its native OTLP endpoint (`/otlp`).
- **Grafana (`grafana`)** — UI exposed at `http://grafana.local` (port `3000`) with Prometheus and Loki pre-provisioned as datasources.

## First-Time Login & Dashboards

1. Open `http://grafana.local` (default initial credentials: `admin` / `admin` — Grafana will prompt you to set a password on first login).
2. Dashboards:
   - **Node Exporter Full:** `1860`
   - **ZFS & SMART Storage Health:** custom `nixos-zfs-smart` (for `zfs_exporter` v2 + `smartctl_exporter`)
   - **Caddy & Docker Logs (Loki):** custom `nixos-logs`

## Sending Custom OTLP Telemetry

All ports (`3000`, `4317`, `4318`) are bound to `127.0.0.1` on the host. Point any OTel-instrumented app or CLI on `nixos` at:

- gRPC: `http://127.0.0.1:4317`
- HTTP: `http://127.0.0.1:4318`
