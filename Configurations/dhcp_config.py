from netmiko import ConnectHandler, NetmikoTimeoutException, NetmikoAuthenticationException
import re

# Dhcp detection identifiers
DHCP_PATTERNS = [
    r"ip dhcp pool",
    r"service dhcp",
    r"dhcp-server",
    r"dhcp enable"
]

# Mapping OS-identifiers → Vendor
VENDOR_FINGERPRINTS = {
    "cisco_ios": ["Cisco IOS", "Cisco Internetwork Operating System"],
    "arista_eos": ["Arista", "EOS"],
    "juniper": ["Juniper", "JUNOS"],
    "nokia_sros": ["TiMOS", "Nokia"],
    "huawei": ["Huawei", "VRP"]
}

# Interface Commands Auto-Discovery
INTERFACE_COMMAND = {
    "cisco_ios": "show ip interface brief",
    "arista_eos": "show ip interface brief",
    "juniper": "show interfaces terse",
    "nokia_sros": "show router interface",
    "huawei": "display ip interface brief"
}


def detect_vendor(show_ver):
    """Check version output & detect vendor"""
    for vendor, patterns in VENDOR_FINGERPRINTS.items():
        for p in patterns:
            if p.lower() in show_ver.lower():
                return vendor
    raise ValueError("Unknown vendor - cannot auto detect")


def extract_network_info(vendor, output):
    """Auto extract Network/Subnet/Gateway"""
    ip_match = re.search(r"(\d+\.\d+\.\d+)\.(\d+)", output)
    if ip_match:
        base = ip_match.group(1)
        return f"{base}.0", "255.255.255.0", f"{base}.1"
    raise ValueError("Failed network auto detect")


def is_dhcp_configured(output):
    return any(re.search(p, output, re.IGNORECASE) for p in DHCP_PATTERNS)


def generate_dhcp_cmds(vendor, pool, net, mask, gw, dns):
    """Vendor templates auto applied"""
    if vendor == "cisco_ios":
        return [
            "service dhcp",
            f"ip dhcp excluded-address {gw}",
            f"ip dhcp pool {pool}",
            f"network {net} {mask}",
            f"default-router {gw}",
            f"dns-server {dns}"
        ]

    if vendor == "arista_eos":
        return [
            f"ip dhcp pool {pool}",
            f"network {net}/{mask}",
            f"default-router {gw}",
            f"dns-server {dns}"
        ]

    if vendor == "juniper":
        return [
            f"set system services dhcp-local-server group {pool} interface ge-0/0/1",
            f"set system services dhcp-local-server group {pool} active-server-group {pool}"
        ]

    if vendor == "huawei":
        return [
            "dhcp enable",
            f"ip pool {pool}",
            f"network {net} mask {mask}",
            f"gateway-list {gw}",
            f"dns-list {dns}"
        ]

    if vendor == "nokia_sros":
        return [
            "configure dhcp-server",
            f"pool {pool}",
            f"subnet {net}/{mask}",
            f"default-router {gw}",
            f"dns-server {dns}"
        ]

    raise ValueError("Vendor template not found")


def configure_dhcp(device, pool="AUTOPOOL", dns="8.8.8.8"):

    try:
        print(f"[CONNECT] → {device['ip']}")
        conn = ConnectHandler(**device)

        show_ver = conn.send_command("show version")
        vendor = detect_vendor(show_ver)
        print(f"[AUTO-DETECTED] Vendor: {vendor}")

        show_run = conn.send_command("show run" if vendor != "juniper" else "show configuration")
        if is_dhcp_configured(show_run):
            conn.disconnect()
            return {"status": "skipped", "message": "DHCP Already Exists"}

        iface_cmd = INTERFACE_COMMAND[vendor]
        iface_output = conn.send_command(iface_cmd)

        net, mask, gw = extract_network_info(vendor, iface_output)
        print(f"[AUTO] Network={net} Subnet={mask} GW={gw}")

        cmds = generate_dhcp_cmds(vendor, pool, net, mask, gw, dns)
        conn.send_config_set(cmds)
        conn.save_config()

        conn.disconnect()
        return {"status": "success", "message": f"DHCP configured on {vendor}"}

    except NetmikoAuthenticationException:
        return {"status": "error", "message": "Bad credentials"}
    except NetmikoTimeoutException:
        return {"status": "error", "message": "Device Unreachable"}
    except ValueError as ve:
        return {"status": "error", "message": str(ve)}
    except Exception as e:
        return {"status": "error", "message": "Unexpected: " + str(e)}



if __name__=="__main__":
    device = {
        "ip": "192.168.1.10",
        "username": "netkode",
        "password": "netkode"
    }

    result = configure_dhcp(device)
    print(result)
