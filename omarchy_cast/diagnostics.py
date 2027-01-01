"""Local observations only. A listening port does not prove LAN reachability."""
import ipaddress
import json
import socket

from . import SINK_PREFIX, config, state, util


def _read(*cmd):
    try:
        result = util.run(list(cmd), timeout=2, check=False)
        return result.stdout.strip() if result.returncode == 0 else ""
    except util.CommandError:
        return ""


def addresses():
    try:
        links = json.loads(_read("ip", "-j", "-4", "addr", "show", "up", "scope", "global"))
    except ValueError:
        return []
    return [a["local"] for link in links for a in link.get("addr_info", [])
            if a.get("family") == "inet" and "local" in a]


def firewall_rules(ips, address, port):
    # Copy only. Never build commands from mDNS names or unvalidated strings.
    rules = []
    try:
        target = ipaddress.IPv4Address(address)
        if not 1 <= int(port) <= 65535 or target.is_unspecified:
            return []
    except (ValueError, TypeError):
        return []
    for source in ips:
        try:
            peer = ipaddress.IPv4Address(source)
        except ValueError:
            continue
        if peer != target and not (peer.is_unspecified or peer.is_multicast or peer.is_loopback):
            rules.append(f"sudo ufw allow proto tcp from {peer} to {target} port {int(port)}")
    return rules


def _peers(live):
    if "peers" in live:
        return live["peers"]
    # A 1.0 receiver can keep playing throughout a widget upgrade.
    if not live.get("pid") or not live.get("port"):
        return []
    rows = _read("ss", "-Htnp", f"sport = :{live['port']}")
    return sorted({line.split()[4].rsplit(":", 1)[0] for line in rows.splitlines()
                   if line.startswith("ESTAB") and len(line.split()) >= 5
                   and f"pid={live['pid']}," in line})


def snapshot(full=False):
    cfg = config.load()
    live = state.read() or {}
    port = live.get("port", cfg["port"])
    bind = live.get("listen", cfg["listen"])
    sinks = _read("pactl", "list", "short", "sinks")
    outputs = []
    for line in sinks.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2 and fields[1].startswith(SINK_PREFIX):
            outputs.append(fields[1][len(SINK_PREFIX):])
    data = dict(name=cfg["display_name"], port=port, peers=_peers(live),
                outputs=outputs, listening=bool(live), audio=bool(sinks))
    if full:
        ips = addresses()
        address = bind if bind and bind != "0.0.0.0" else next(iter(ips), "")
        data.update(address=address, assigned=address in ips, addresses=ips,
                    active=_read("systemctl", "--user", "is-active", "omarchy-cast-receiver") == "active",
                    pipewire=_read("systemctl", "--user", "is-active", "pipewire") == "active",
                    avahi=_read("systemctl", "is-active", "avahi-daemon") == "active",
                    rules=firewall_rules(cfg["allowed_ips"], address, port) if address in ips else [])
    return data


def connection_error(address, port):
    endpoint = f"{address}:{port}"
    try:
        with socket.create_connection((address, port), timeout=2):
            return f"{endpoint} accepts TCP. Check the receiver allowlist and audio service."
    except TimeoutError:
        return f"{endpoint} timed out. Check the network and TCP {port} firewall rules."
    except ConnectionRefusedError:
        return f"{endpoint} refused the connection. Check the receiver and listening port."
    except OSError:
        return f"Cannot reach {endpoint}. Check the LAN address and network route."
