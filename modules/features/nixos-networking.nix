_:
let
  tailScalePort = 41641;

  localServices = {
    jellyfin = 8096;
    sonarr = 8989;
    radarr = 7878;
    lidarr = 8686;
    prowlarr = 9696;
    jackett = 9117;
    seerr = 5055;
    qbittorrent = 8081;
    lounge = 9000;
    bazarr = 6767;
    romarr = 6868;
    home = 7575;
    homarr = 7575;
    logs = 8082;
    grafana = 3000;
  };
in
{
  flake.modules.nixos.networking =
    { lib, pkgs, ... }:
    {
      networking = {
        networkmanager.enable = true;
        nat.enable = true;
        wireguard.enable = false;
        firewall = {
          allowedTCPPorts = lib.unique (
            [
              53
              80
              111
              2049
              8050
              8080
              20048
              tailScalePort
            ]
            ++ lib.attrValues localServices
          );
          allowedUDPPorts = [
            53
            80
            111
            2049
            5055
            6881
            8050
            8081
            8096
            9117
            20048
            tailScalePort
            51280
          ];
          checkReversePath = false;
        };
      };

      services = {
        openssh.enable = true;
        resolved.enable = true;
        iperf3 = {
          enable = true;
          openFirewall = true;
        };
        avahi = {
          enable = true;
          nssmdns4 = true;
          openFirewall = true;
          publish = {
            enable = true;
            addresses = true;
            workstation = true;
            userServices = true;
          };
        };
        tailscale = {
          enable = true;
          port = tailScalePort;
          extraSetFlags = [ "--accept-dns=false" ];
        };
        caddy = {
          enable = true;
          virtualHosts =
            (lib.mapAttrs' (
              name: port:
              lib.nameValuePair "http://${name}.local" {
                extraConfig = ''
                  reverse_proxy http://127.0.0.1:${toString port}
                '';
              }
            ) localServices)
            // {
              "http://nixos.local" = {
                extraConfig = ''
                  handle /jellyfin* {
                    reverse_proxy http://127.0.0.1:8096
                  }
                  handle {
                    reverse_proxy http://127.0.0.1:7575
                  }
                '';
              };
            };
        };
      };

      systemd.services = lib.mapAttrs' (
        name: _port:
        lib.nameValuePair "avahi-alias-${name}" {
          description = "Publish ${name}.local via Avahi mDNS";
          after = [
            "avahi-daemon.service"
            "network-online.target"
          ];
          wants = [
            "avahi-daemon.service"
            "network-online.target"
          ];
          wantedBy = [ "multi-user.target" ];
          serviceConfig = {
            Restart = "on-failure";
            RestartSec = "5s";
          };
          script = ''
            IP=$(${pkgs.iproute2}/bin/ip -4 route get 1.1.1.1 | ${pkgs.gawk}/bin/awk '{for (i=1;i<=NF;i++) if ($i=="src") {print $(i+1); exit}}')
            if [ -z "$IP" ]; then
              echo "Error: Could not determine primary IPv4 address" >&2
              exit 1
            fi
            exec ${pkgs.avahi}/bin/avahi-publish -a -R "${name}.local" "$IP"
          '';
        }
      ) localServices;

      environment.systemPackages = [ pkgs.tailscale ];
    };
}
