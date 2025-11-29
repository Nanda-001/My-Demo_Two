from netmiko import ConnectHandler, SSHDetect
import re
import json

visited = set()
device_inventory = {}
START_IP = "192.168.1.1"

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
        try:
            conn.enable()
        except:
            pass  # Some non-Cisco devices have no enable mode
        return conn
    except:
        return None


# ---------------- NEIGHBOR PARSERS ---------------- #

def parse_cdp_neighbors(output):
    neighbors = []
    if not output or "Device ID" not in output:
        return neighbors

    sections = output.split("Device ID:")
    for sec in sections[1:]:
        nb = {}
        lines = sec.strip().splitlines()
        nb["hostname"] = lines[0].strip()

        ip = re.search(r"IP address: (\S+)", sec)
        nb["ip"] = ip.group(1) if ip else None

        neighbors.append(nb)
    return neighbors


def parse_lldp_neighbors(output):
    neighbors = []
    if not output:
        return neighbors

    blocks = re.split(r"Local Port|\n\s*\n", output)

    for block in blocks:
        if "Chassis id" not in block:
            continue

        nb = {}

        host = re.search(r"System Name:\s*(\S+)", block)
        nb["hostname"] = host.group(1) if host else None

        ip = re.search(r"Management Address:\s*(\S+)", block)
        nb["ip"] = ip.group(1) if ip else None

        if nb["hostname"]:
            neighbors.append(nb)

    return neighbors


# ---------------- VENDOR DETECTION ---------------- #

def get_vendor(output):
    if "Cisco IOS" in output or "Cisco NX-OS" in output:
        return "Cisco"
    if "JUNOS" in output:
        return "Juniper"
    if "Arista" in output:
        return "Arista"
    if "HP Comware" in output or "HPE" in output:
        return "HPE"
    if "Dell" in output:
        return "Dell"
    return "Unknown"


# ---------------- INVENTORY UPDATE ---------------- #

def update_inventory(info):
    hostname = info["hostname"]

    if hostname not in device_inventory:
        device_inventory[hostname] = {
            "hostname": hostname,
            "vendor": info["vendor"],
            "interfaces": [info["ip"]],
            "neighbors": [],
            "username": USERNAME,
            "password": PASSWORD
        }
    else:
        if info["ip"] not in device_inventory[hostname]["interfaces"]:
            device_inventory[hostname]["interfaces"].append(info["ip"])


# ---------------- INFO COLLECTION ---------------- #

def enable_lldp_if_required(conn, vendor):
    try:
        if vendor != "Cisco":
            conn.send_config_set([
                "lldp run",
                "interface all",
                "lldp transmit",
                "lldp receive"
            ])
    except:
        pass


def collect_info(conn, ip):
    info = {"ip": ip}

    hostname = conn.send_command("show run | include hostname").strip()
    info["hostname"] = hostname.replace("hostname ", "") if hostname else ip

    ver = conn.send_command("show version")
    info["vendor"] = get_vendor(ver)

    # Enable LLDP if not Cisco
    enable_lldp_if_required(conn, info["vendor"])

    # Try CDP first
    cdp_output = conn.send_command("show cdp neighbors detail")
    neighbors = parse_cdp_neighbors(cdp_output)

    # If no CDP neighbors → use LLDP
    if len(neighbors) == 0:
        lldp_output = conn.send_command("show lldp neighbors detail")
        neighbors = parse_lldp_neighbors(lldp_output)

    info["neighbors"] = neighbors
    return info


# ---------------- DISCOVERY ENGINE ---------------- #

def discover(ip):
    if ip in visited:
        return
    visited.add(ip)

    conn = connect(ip)
    if conn is None:
        return

    info = collect_info(conn, ip)
    update_inventory(info)

    hostname = info["hostname"]
    print(f"\n[DISCOVERED] {hostname} - IP: {ip}")
    print(" → Neighbors:")
    for nb in info["neighbors"]:
        print(f"    {nb['hostname']} ({nb['ip']})")

        if nb["hostname"] not in device_inventory[hostname]["neighbors"]:
            device_inventory[hostname]["neighbors"].append(nb["hostname"])

    # Recursive discovery
    for nb in info["neighbors"]:
        if nb["ip"]:
            discover(nb["ip"])

    conn.disconnect()


# ---------------- MAIN ---------------- #

if __name__ == "__main__":
    discover(START_IP)

    with open("unique_network_inventory.json", "w") as f:
        json.dump(list(device_inventory.values()), f, indent=4)

    print("\n[✓ COMPLETE] Saved: unique_network_inventory.json")
