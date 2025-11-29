from netmiko import ConnectHandler
import re
import json

visited = set()
device_inventory = []

USERNAME = "netkode"
PASSWORD = "netkode"


def connect(ip):
    try:
        device = {
            "device_type": "autodetect",
            "host": ip,
            "username": USERNAME,
            "password": PASSWORD,
        }
        conn = ConnectHandler(**device)
        conn.enable()
        return conn
    except Exception as e:
        print(f"[ERROR] Cannot connect to {ip}: {e}")
        return None


def parse_unique_neighbors(output):
    neighbors = re.findall(r"IP address: (\S+)", output)
    return list(set(neighbors))


def classify_device(conn, vendor):
    """
    Decide if device is Router / L3 Switch / L2 Switch
    without hostname dependency.
    """

    # Check routing support
    try:
        route = conn.send_command("show ip route", use_textfsm=True)
        has_routes = bool(route and "entries" in route)
    except:
        has_routes = False

    # Check routed ports (Layer 3 interfaces)
    try:
        int_status = conn.send_command("show ip interface brief", use_textfsm=True)
        l3_ints = [i for i in int_status if i.get("ipaddr") not in ["unassigned", None]]
    except:
        l3_ints = []

    # Logic
    if vendor == "Cisco":
        try:
            ip_routing = conn.send_command("show run | include ip routing")
            if "ip routing" in ip_routing:
                return "L3 Switch"
        except:
            pass

    # Routers: usually multiple routing entries + L3 ports
    if has_routes and len(l3_ints) >= 2:
        return "Router"

    # If no routing → L2 Switch
    return "L2 Switch"


def parse_os_details(output):
    details = {"vendor": "Unknown"}

    if "Cisco IOS" in output:
        details["vendor"] = "Cisco"
    elif "JUNOS" in output:
        details["vendor"] = "Juniper"
    elif "Arista" in output or "EOS" in output:
        details["vendor"] = "Arista"
    elif "ProCurve" in output or "Aruba" in output:
        details["vendor"] = "HP"

    return details


def collect_device_info(conn, ip):
    info = {"ip": ip}

    # Extract vendor
    version_output = conn.send_command("show version")
    os_details = parse_os_details(version_output)
    info["vendor"] = os_details["vendor"]

    # Identify device type
    info["device_type"] = classify_device(conn, info["vendor"])

    # Get hostname (safe, keeps informational only)
    hostname = conn.send_command("show run | include hostname").strip()
    info["hostname"] = hostname.replace("hostname ", "") if hostname else "Unknown"

    return info


def discover(ip):
    if ip in visited:
        return
    print(f"\n[OK] Connecting → {ip}")
    visited.add(ip)

    conn = connect(ip)
    if conn is None:
        return

    # Get neighbors but DO NOT store in JSON
    cdp_out = conn.send_command("show cdp neighbors detail")
    neighbors = parse_unique_neighbors(cdp_out)

    info = collect_device_info(conn, ip)
    print(f"[INFO] {ip} → {info['device_type']} → Neighbors: {neighbors}")

    device_inventory.append(info)

    for n in neighbors:
        discover(n)

    conn.disconnect()


if __name__ == "__main__":
    START_IP = "192.168.1.1"
    discover(START_IP)

    with open("network_inventory.json", "w") as f:
        json.dump(device_inventory, f, indent=4)

    print("\n✨ DISCOVERY COMPLETE → network_inventory.json")
