# Immich Photo & Video Backup (NVIDIA GPU Accelerated)

Deployed to `/home/drif/code/services/immich` on `nixos` by `modules/features/nixos-immich.nix`.

## Storage & Security

- **Media library:** `/kyogre/immich` (bulk photo/video storage on ZFS pool `kyogre`).
- **PostgreSQL database:** `/home/drif/code/services/immich/postgres` (local NVMe for fast vector/metadata queries).
- **Secrets:** `immich.service` generates a random `DB_PASSWORD` once into untracked `/home/drif/code/services/immich/.env` (`chmod 600`) and never overwrites it.
- **Network isolation:** Bound strictly to `127.0.0.1:2283`, served on LAN via Caddy (`http://immich.local`) and over Tailscale via `tailscale serve` (`https://nixos.tail4177bc.ts.net:2283`). External shared Tailscale peers (such as `sand-01`) are blocked at the host firewall (`nixos-ts-in`).

## iOS App Setup (Automatic LAN <-> Tailscale Switching)

1. Open `http://immich.local` on LAN (or `https://nixos.tail4177bc.ts.net:2283` over Tailscale) and create your admin account.
2. In **Administration -> Settings -> Video Transcoding Settings**, enable **Hardware Acceleration -> NVENC** (GPU is passed through via NVIDIA CDI). Machine Learning (`immich-machine-learning:release-cuda`) uses CUDA automatically.
3. In the **Immich iOS app**:
   - Sign in using `https://nixos.tail4177bc.ts.net:2283`
   - Go to **Settings -> Networking -> Auto Endpoint Switching**:
     - **Home Wi-Fi SSID -> Local URL:** `http://immich.local`
     - **External URL:** `https://nixos.tail4177bc.ts.net:2283`
   - Enable **Background Backup** so new photos sync automatically.

## Backups

`kyogre` is a 2-disk stripe with no drive redundancy. Back up `/kyogre/immich/library`, `/kyogre/immich/upload`, `/kyogre/immich/backups` (Immich's built-in nightly DB dumps), and `/home/drif/code/services/immich/.env` off-box (e.g. `restic` to Backblaze B2 / Cloudflare R2).
