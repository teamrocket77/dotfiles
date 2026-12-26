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
      services = {
        xserver.videoDrivers = [ "nvidia" ];
        smartd = {
          enable = true;
          autodetect = true;
          # Monitor all attributes; short self-test Sun 02:00, long self-test 1st of month 03:00
          defaults.autodetected = "-a -o on -S on -s (S/../../7/02|L/../01/./03)";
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
