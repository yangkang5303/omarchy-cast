import ipaddress
import socket
import subprocess

from . import SERVICE_TYPE
from . import config
from . import util


def _parse_txt(raw):
    props = {}
    cleaned = raw.replace('"', " ").strip()
    for token in cleaned.split():
        if "=" in token:
            key, value = token.split("=", 1)
            props[key] = value
    return props


def _local(address):
    # A bind without listen does not expose a port.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((address, 0))
        except OSError:
            return False
        return True


def discover(timeout=6):
    cmd = ["avahi-browse", "-rtpl", SERVICE_TYPE]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        output = proc.stdout
        if proc.returncode and not output:
            raise util.CommandError(cmd, proc.returncode, "Discovery failed. Check avahi-daemon.")
    except FileNotFoundError:
        raise util.CommandError(cmd, 127, "avahi-browse: not found")
    except subprocess.TimeoutExpired as exc:
        # An unrelated unresolved service can delay the entire browse.
        output = (exc.stdout or b"").decode(errors="replace").rpartition("\n")[0]
        if not output:
            raise util.CommandError(cmd, 124, "timed out")
    return _parse_hosts(output)


def _parse_hosts(output):
    hosts = {}
    for line in output.splitlines():
        if not line.startswith("="):
            continue
        parts = line.split(";")
        if len(parts) < 9:
            continue
        _, iface, _, service, _type, _domain, hostname, address, port = parts[:9]
        if iface == "lo":
            continue
        # The mDNS transport can be IPv6 even for an A record.
        try:
            ip = ipaddress.IPv4Address(address)
        except ValueError:
            continue
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or _local(address):
            continue
        txt = ";".join(parts[9:])
        props = _parse_txt(txt)
        # Published by the other host, so it is whatever that host chose:
        # keep it printable and bounded before it reaches a list or a label.
        name = props.get("name") or service
        name = "".join(c for c in name if c.isprintable())[:64] or service
        entry = {
            "name": name,
            "service": service,
            "hostname": hostname,
            "address": address,
            "port": int(port) if port.isdigit() else config.load()["port"],
            "proto": "IPv4",
        }
        hosts.setdefault(name, entry)
    return list(hosts.values())


def resolve(target=None, hosts=None):
    hosts = hosts if hosts is not None else discover()
    if not hosts:
        raise LookupError("no hosts found on the local network")
    if target is None:
        if len(hosts) == 1:
            return hosts[0]
        raise LookupError("multiple hosts found; specify one: " + ", ".join(h["name"] for h in hosts))
    if target.isdigit():
        index = int(target)
        if 0 <= index < len(hosts):
            return hosts[index]
    lowered = target.lower()
    for host in hosts:
        if lowered in (
            host["name"].lower(),
            host["hostname"].lower(),
            host["address"].lower(),
        ):
            return host
    matches = [h for h in hosts if lowered in h["name"].lower() or lowered in h["address"]]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise LookupError("ambiguous target, matches: " + ", ".join(h["name"] for h in matches))
    raise LookupError(f"host not found: {target}")


def publish_address(address):
    # Give the service its own A record, independent of the host's AAAA records.
    ip = ipaddress.IPv4Address(address)
    host = f"omarchy-cast-{str(ip).replace('.', '-')}.local"
    return host, subprocess.Popen(
        ["avahi-publish-address", "-R", host, str(ip)],
        stdout=subprocess.DEVNULL,
    )


def publish(display_name, port, host=None):
    return subprocess.Popen(
        [
            "avahi-publish-service",
            *(["-H", host] if host else []),
            display_name,
            SERVICE_TYPE,
            str(port),
            f"name={display_name}",
            f"port={port}",
            "ver=1",
        ],
        stdout=subprocess.DEVNULL,
    )
