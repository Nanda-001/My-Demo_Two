from netmiko import ConnectHandler, SSHDetect
import re
import json
from inventory import load_inventory, save_inventory

# Globals reset every API execution
visited = set()
device_inventory = {}  # hostname → device object

USERNAME = "netkode"
PASSWORD = "netkode"


def autodetect_device(ip):
    try:
        base = {
            "device_type": "autodetect",
            "host": ip,
            "username": USERNAME,
            "password": PASSWORD,
        }
        detector = SSHDetect(**base)
        best_match = detector.autodetect()

        if not best_match:
            print(f"[ERROR] Autodetect failed for {ip}")
            return None

        print(f"[OK] {ip} detected as {best_match}")
        base["device_type"] = best_match
        conn = ConnectHandler(**base)
        conn.enable()
        return conn

    except Exception as e:
        print(f"[ERROR] Connect failed for {ip}: {e}")
        return None


def get_vendor(output):
    if "Cisco IOS" in output:
        return "Cisco"
    elif "JUNOS" in output:
        return "Juniper"
    elif "Arista" in output:
        return "Arista"
    return "Unknown"


def parse_neighbors_cdp(output):
    neighbors = []
    sections = output.split("Device ID:")
    for sec in sections[1:]:
        lines = sec.strip().splitlines()
        hostname = lines[0].strip()
        ip_match = re.search(r"IP address: (\S+)", sec)
        neighbors.append({
            "hostname": hostname,
            "ip": ip_match.group(1) if ip_match else None
        })
    return neighbors


def update_inventory(info):
    hostname = info["hostname"]
    ip = info["ip"]

    if hostname not in device_inventory:
        device_inventory[hostname] = {
            "hostname": hostname,
            "vendor": info["vendor"],
            "interfaces": [ip],
            "neighbors": [],
            "username": USERNAME,
            "password": PASSWORD
        }
    else:
        if ip not in device_inventory[hostname]["interfaces"]:
            device_inventory[hostname]["interfaces"].append(ip)


def collect_info(conn, ip):
    info = {"ip": ip}

    try:
        hostname = conn.send_command("show run | include hostname").strip()
        info["hostname"] = hostname.replace("hostname ", "") if hostname else ip
    except:
        info["hostname"] = ip

    try:
        ver = conn.send_command("show version")
        info["vendor"] = get_vendor(ver)
    except:
        info["vendor"] = "Unknown"

    try:
        cdp = conn.send_command("show cdp neighbors detail")
        info["neighbors"] = parse_neighbors_cdp(cdp)
    except:
        info["neighbors"] = []

    return info


def discover(ip):
    if ip in visited:
        return
    visited.add(ip)

    print(f"\n[SCAN] {ip}")
    conn = autodetect_device(ip)
    if conn is None:
        return

    info = collect_info(conn, ip)
    update_inventory(info)

    hostname = info["hostname"]
    print(f"[DISCOVERED] {hostname} - IPs: {device_inventory[hostname]['interfaces']}")

    neighbor_ips = []
    for nb in info["neighbors"]:
        print(f" → Neighbor: {nb['hostname']} ({nb['ip']})")
        if nb["hostname"] not in device_inventory[hostname]["neighbors"]:
            device_inventory[hostname]["neighbors"].append(nb["hostname"])
        if nb["ip"]:
            neighbor_ips.append(nb["ip"])

    for nip in neighbor_ips:
        discover(nip)

    conn.disconnect()


def run_discovery_api(start_ip: str):
    global visited, device_inventory

    visited = set()
    device_inventory = {}

    try:
        discover(start_ip)

        try:
            existing = load_inventory()
        except:
            existing = []

        merged = {d["hostname"]: d for d in existing}
        for h, d in device_inventory.items():
            merged[h] = d

        final_list = list(merged.values())
        save_inventory(final_list)

        return {
            "status": "success",
            "total_devices": len(final_list),
            "new_devices": list(device_inventory.values()),
            "all_devices": final_list,
        }

    except Exception as e:
        return {"status": "error", "message": str(e)}


if __name__ == "__main__":
    START = "192.168.1.1"
    result = run_discovery_api(START)
    print(json.dumps(result, indent=4))
