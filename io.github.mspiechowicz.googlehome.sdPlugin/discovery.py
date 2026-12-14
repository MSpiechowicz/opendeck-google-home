"""On-demand local smart home discovery."""
import json
import socket
import selectors
import time

SERVICES = {
    "_matter._tcp.local.": "Matter",
    "_matterc._udp.local.": "Matter setup",
    "_googlecast._tcp.local.": "Google Cast",
    "_hue._tcp.local.": "Hue bridge",
    "_hap._tcp.local.": "HomeKit",
    "_shelly._tcp.local.": "Shelly",
    "_esphomelib._tcp.local.": "ESPHome",
    "_wled._tcp.local.": "WLED",
    "_home-assistant._tcp.local.": "Home Assistant",
}


class Devices:
    def __init__(self):
        self.items = {}

    def add_service(self, zc, kind, name):
        if len(self.items) >= 128:
            return
        label = name.removesuffix("." + kind)
        if kind == "_googlecast._tcp.local.":
            info = zc.get_service_info(kind, name, timeout=250)
            if info:
                label = (info.properties.get(b"fn") or b"").decode(errors="replace") or label
        label = " ".join(label.split())[:100]
        if label:
            self.items[kind, name] = {"name": label, "source": SERVICES[kind]}
            if kind.startswith("_matter"):
                self.items[kind, name]["hint"] = True

    update_service = add_service

    def remove_service(self, zc, kind, name):
        self.items.pop((kind, name), None)


def announcement(port, packet, address):
    if port == 4002:
        msg = json.loads(packet)["msg"]
        if msg["cmd"] != "scan":
            return None
        sku = msg["data"]["sku"]
        if not isinstance(sku, str) or not sku.isalnum() or len(sku) > 16:
            return None
        source = "Govee " + sku
    else:
        import tinytuya
        data = json.loads(tinytuya.decrypt_udp(packet))
        if not isinstance(data, dict) or not data.get("gwId"):
            return None
        source = "Tuya Wi-Fi"
    return dict(name=address, source=source, hint=True)


def request_tuya(sock):
    # Reuse the listener so replies to the source port also reach the picker.
    from tinytuya.scanner import send_discovery_request
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        route.connect(("255.255.255.255", 7000))
        address = route.getsockname()[0]
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    send_discovery_request({address: {"broadcast": "255.255.255.255", "socket": sock}})


def listen(seconds):
    found = {}
    with selectors.DefaultSelector() as selector:
        for port in (4002, 6666, 6667, 7000):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("", port))
                sock.setblocking(False)
                if port == 4002:
                    group = "239.255.255.250"
                    sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                                    socket.inet_aton(group) + socket.inet_aton("0.0.0.0"))
                    sock.sendto(b'{"msg":{"cmd":"scan","data":{"account_topic":"reserve"}}}',
                                (group, 4001))
                elif port == 7000:
                    request_tuya(sock)
                selector.register(sock, selectors.EVENT_READ, port)
            except (ImportError, OSError) as exc:
                sock.close()
                print("Discovery port unavailable:", port, str(exc), flush=True)
        end = time.monotonic() + seconds
        try:
            while (remaining := end - time.monotonic()) > 0 and len(found) < 128:
                for key, _ in selector.select(remaining):
                    try:
                        packet, (address, _) = key.fileobj.recvfrom(4096)
                        device = announcement(key.data, packet, address)
                    except Exception:
                        # Unrelated datagrams and unsupported Tuya formats are expected.
                        continue
                    if device:
                        found[address] = device
        finally:
            for key in list(selector.get_map().values()):
                key.fileobj.close()
    return list(found.values())


def discover(seconds=6):
    from zeroconf import ServiceBrowser, Zeroconf

    devices = Devices()
    with Zeroconf() as zc:
        with ServiceBrowser(zc, list(SERVICES), listener=devices):
            hints = listen(seconds)
    return hints + sorted(devices.items.values(), key=lambda item: (
        item["source"] == "Google Cast", item["name"].casefold()))
