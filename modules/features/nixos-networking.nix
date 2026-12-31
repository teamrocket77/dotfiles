_:
let
  tailScalePort = 41641;

  localServices = {
    jellyfin = 8096;
    tunarr = 8000;
    tdarr = 8265;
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
    suggestarr = 5000;
    notifiarr = 5454;
    slskd = 5030;
    home = 7575;
    homarr = 7575;
    logs = 8082;
    grafana = 3000;
    immich = 2283;
  };
  # Owned Tailscale devices allowed to initiate connections to nixos over tailscale0.
  # External shared peers (e.g. sand-01 / 100.112.40.44) are dropped at the host
  # firewall by default while outbound traffic from nixos remains unaffected.
  allowedTailscaleIPv4 = [
    "100.122.206.115/32" # darth-cradler (iOS)
    "100.126.192.67/32" # vice (macOS)
  ];
  allowedTailscaleIPv6 = [
    "fd7a:115c:a1e0::6c31:ce74/128" # darth-cradler (iOS)
    "fd7a:115c:a1e0::e531:c044/128" # vice (macOS)
  ];

  nixosHomeCaddyConfig = ''
    handle /jellyfin* {
      reverse_proxy http://127.0.0.1:8096
    }
    handle {
      reverse_proxy http://127.0.0.1:7575
    }
  '';
in
{
  flake.modules.nixos.networking =
    { lib, pkgs, ... }:
    {
      networking = {
        networkmanager = {
          enable = true;
          ensureProfiles.profiles.enp4s0-static = {
            connection = {
              id = "enp4s0-static";
              type = "ethernet";
              interface-name = "enp4s0";
              autoconnect = true;
              autoconnect-priority = 100;
            };
            ipv4 = {
              method = "manual";
              address1 = "192.168.0.194/16,192.168.0.1";
              dns = "192.168.0.1;1.1.1.1;";
            };
            ipv6 = {
              method = "auto";
            };
          };
          dispatcherScripts = [
            {
              source = pkgs.writeShellScript "restart-avahi-aliases" ''
                iface="$1"
                action="$2"
                case "$iface:$action" in
                  enp4s0:up | enp4s0:dhcp4-change)
                    ${pkgs.systemd}/bin/systemctl try-restart 'avahi-alias-*.service' || true
                    ;;
                esac
              '';
              type = "basic";
            }
          ];
        };
        nat.enable = true;
        wireguard.enable = false;
        firewall = {
          # All localServices backends are bound to 127.0.0.1 and served via Caddy (:80).
          allowedTCPPorts = [
            53
            80
            111
            2049
            8050
            8080
            8096
            20048
            tailScalePort
          ];
          allowedUDPPorts = [
            53
            80
            111
            2049
            6881
            8050
            20048
            tailScalePort
            51280
          ];
          checkReversePath = false;
          extraCommands = ''
            iptables -N nixos-ts-in 2>/dev/null || iptables -F nixos-ts-in
            ${lib.concatMapStringsSep "\n" (
              ip: "iptables -A nixos-ts-in -s ${ip} -j RETURN"
            ) allowedTailscaleIPv4}
            iptables -A nixos-ts-in -j DROP
            iptables -D nixos-fw -i tailscale0 -m conntrack --ctstate NEW -j nixos-ts-in 2>/dev/null || true
            iptables -I nixos-fw 1 -i tailscale0 -m conntrack --ctstate NEW -j nixos-ts-in

            ip6tables -N nixos-ts-in 2>/dev/null || ip6tables -F nixos-ts-in
            ${lib.concatMapStringsSep "\n" (
              ip: "ip6tables -A nixos-ts-in -s ${ip} -j RETURN"
            ) allowedTailscaleIPv6}
            ip6tables -A nixos-ts-in -j DROP
            ip6tables -D nixos-fw -i tailscale0 -m conntrack --ctstate NEW -j nixos-ts-in 2>/dev/null || true
            ip6tables -I nixos-fw 1 -i tailscale0 -m conntrack --ctstate NEW -j nixos-ts-in
          '';
          extraStopCommands = ''
            iptables -D nixos-fw -i tailscale0 -m conntrack --ctstate NEW -j nixos-ts-in 2>/dev/null || true
            iptables -F nixos-ts-in 2>/dev/null || true
            iptables -X nixos-ts-in 2>/dev/null || true

            ip6tables -D nixos-fw -i tailscale0 -m conntrack --ctstate NEW -j nixos-ts-in 2>/dev/null || true
            ip6tables -F nixos-ts-in 2>/dev/null || true
            ip6tables -X nixos-ts-in 2>/dev/null || true
          '';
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
          # Restrict mDNS to physical LAN NICs so Docker veth/bridge churn
          # cannot stall avahi-publish probes or advertise container link-local IPs.
          allowInterfaces = [ "enp4s0" ];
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
                extraConfig = nixosHomeCaddyConfig;
              };
              "http://192.168.0.194" = {
                extraConfig = nixosHomeCaddyConfig;
              };
              "http://nixos.tail4177bc.ts.net" = {
                extraConfig = nixosHomeCaddyConfig;
              };
              # LAN-only Jellyfin port 8096 proxy for TVs/projectors that append :8096
              # or lack .local mDNS support. Bound strictly to 192.168.0.194 (not tailscale0).
              "http://:8096" = {
                extraConfig = ''
                  bind 192.168.0.194
                  reverse_proxy http://127.0.0.1:8096
                '';
              };
            };
        };
      };

      systemd.services =
        (lib.mapAttrs' (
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
            partOf = [ "avahi-daemon.service" ];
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
        ) localServices)
        // {
          caddy = {
            after = [ "network-online.target" ];
            wants = [ "network-online.target" ];
          };
        };

      environment.systemPackages = [ pkgs.tailscale ];
    };
}
