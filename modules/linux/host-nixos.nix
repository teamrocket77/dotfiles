{ inputs, config, ... }:
let
  hardware =
    {
      config,
      lib,
      pkgs,
      modulesPath,
      ...
    }:
    {
      imports = [
        (modulesPath + "/installer/scan/not-detected.nix")
      ];

      networking = {
        hostName = "nixos";
        hostId = "ab90add0";
        useDHCP = lib.mkDefault true;
      };

      nixpkgs.hostPlatform = lib.mkDefault "x86_64-linux";
      system.stateVersion = "24.05";

      boot = {
        loader = {
          systemd-boot = {
            enable = true;
            configurationLimit = 5;
          };
          efi.canTouchEfiVariables = true;
        };
        supportedFilesystems = [ "zfs" ];
        zfs = {
          extraPools = [ "kyogre" ];
          forceImportRoot = false;
        };
        initrd.availableKernelModules = [
          "xhci_pci"
          "ahci"
          "nvme"
          "usbhid"
          "usb_storage"
          "sd_mod"
          "zfs"
        ];
        kernelModules = [ "kvm-intel" ];
        kernelParams = [
          # Cap ZFS ARC at 12 GiB so heavy /kyogre reads do not push containers into swap
          "zfs.zfs_arc_max=12884901888"
          # Keep at least 2 GiB free headroom before ARC grows
          "zfs.zfs_arc_sys_free=2147483648"
        ];
      };

      fileSystems."/" = {
        device = "/dev/disk/by-uuid/196ce652-35d4-4ed8-9360-2e2f20f4ebbc";
        fsType = "ext4";
      };

      fileSystems."/boot" = {
        device = "/dev/disk/by-uuid/0B52-08D4";
        fsType = "vfat";
        options = [
          "fmask=0077"
          "dmask=0077"
        ];
      };

      swapDevices = [
        { device = "/dev/disk/by-uuid/6b98ce45-9cb2-455e-8601-0d0a729ea5ab"; }
      ];

      hardware.cpu.intel.updateMicrocode = lib.mkDefault config.hardware.enableRedistributableFirmware;
      services =
        let
          smartdDiscordNotify = pkgs.writeShellScript "smartd-discord-notify" ''
            set -euo pipefail
            ENV_FILE="/home/drif/code/services/media-stack/discord-bot.env"
            if [ ! -r "$ENV_FILE" ]; then
              echo "smartd-discord-notify: missing $ENV_FILE" >&2
              exit 0
            fi
            set -a
            # shellcheck disable=SC1090
            source "$ENV_FILE"
            set +a
            BODY=$(cat || true)
            export SMARTD_STDIN_BODY="$BODY"
            exec ${pkgs.python3}/bin/python3 - <<'PY'
            import json, os, urllib.request

            token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
            channel = os.environ.get("DISCORD_CHANNEL_ID", "").strip()
            if not token or not channel:
                raise SystemExit(0)

            device = os.environ.get("SMARTD_DEVICESTRING") or os.environ.get("SMARTD_DEVICE") or "unknown"
            failtype = os.environ.get("SMARTD_FAILTYPE") or "SMART Event"
            msg = os.environ.get("SMARTD_MESSAGE") or os.environ.get("SMARTD_FULLMESSAGE") or os.environ.get("SMARTD_STDIN_BODY") or "SMART alert triggered"
            is_test = failtype.lower() == "emailtest"

            embed = {
                "title": f"{'🧪 SMARTd Test Alert' if is_test else '🚨 SMARTd Drive Alert'}: {device}",
                "description": msg[:3900],
                "color": 0x3498DB if is_test else 0xE74C3C,
                "fields": [
                    {"name": "Event Type", "value": f"`{failtype}`", "inline": True},
                    {"name": "Host", "value": "`nixos`", "inline": True},
                ],
                "footer": {"text": "smartd · Samsung 870 EVO / NVMe Monitor"},
            }
            req = urllib.request.Request(
                f"https://discord.com/api/v10/channels/{channel}/messages",
                data=json.dumps({"embeds": [embed]}).encode("utf-8"),
                headers={
                    "Authorization": f"Bot {token}",
                    "Content-Type": "application/json",
                    "User-Agent": "HomelabSmartd (https://local, 1.0)",
                },
                method="POST",
            )
            urllib.request.urlopen(req, timeout=15).read()
            PY
          '';
        in
        {
          journald.extraConfig = ''
            SystemMaxUse=500M
            MaxRetentionSec=1month
          '';
          xserver.videoDrivers = [ "nvidia" ];
          smartd = {
            enable = true;
            autodetect = true;
            # Monitor all attributes + temp (-W diff,info,crit); short self-test Sun 02:00, long self-test 1st of month 03:00
            defaults.autodetected = "-a -o on -S on -W 4,55,65 -s (S/../../7/02|L/../01/./03)";
            notifications.mail = {
              enable = true;
              recipient = "discord";
              mailer = "${smartdDiscordNotify}";
            };
          };
          zfs = {
            autoScrub = {
              enable = true;
              interval = "Sun, 04:00";
            };
            trim = {
              enable = true;
              interval = "Mon, 03:00";
            };
          };
        };

      # Tune ZFS pool kyogre for large sequential media/photo workloads and lower SSD wear.
      systemd.services.zfs-kyogre-tune = {
        description = "Apply ZFS dataset tuning (atime=off, recordsize=1M) to kyogre";
        after = [ "zfs-mount.service" ];
        requires = [ "zfs-mount.service" ];
        wantedBy = [ "multi-user.target" ];
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
        };
        script = ''
          set -euo pipefail
          ZFS="${pkgs.zfs}/bin/zfs"
          if [ "$("$ZFS" get -H -o value atime kyogre)" != "off" ]; then
            "$ZFS" set atime=off kyogre
          fi
          if [ "$("$ZFS" get -H -o value recordsize kyogre)" != "1M" ]; then
            "$ZFS" set recordsize=1M kyogre
          fi
        '';
      };

      hardware = {
        graphics = {
          enable = true;
          extraPackages = with pkgs; [
            intel-media-driver
            vpl-gpu-rt
            nvidia-vaapi-driver
            intel-compute-runtime
            libva-utils
          ];
        };
        nvidia-container-toolkit.enable = true;
        nvidia = {
          modesetting.enable = true;
          nvidiaSettings = true;
          open = true;
          package = config.boot.kernelPackages.nvidiaPackages.stable;
          powerManagement = {
            enable = false;
            finegrained = false;
          };
        };
      };
    };
in
{
  flake.modules.nixos.nixos = {
    imports =
      (with config.flake.modules.nixos; [
        nix
        user-corvi
        user-drif
        zsh
        bash
        tmux
        vim
        git
        firefox
        terminals
        dev-tools
        desktop
        networking
        media-host
        observability
        homarr
        immich
        rex
        antigravity
        nh
      ])
      ++ [ hardware ];
  };

  flake.nixosConfigurations.nixos = inputs.nixpkgs.lib.nixosSystem {
    modules = [ config.flake.modules.nixos.nixos ];
  };
}
