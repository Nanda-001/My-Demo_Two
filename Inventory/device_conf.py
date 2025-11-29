from netmiko import ConnectHandler
import json
import re

def detect_vendor(output):
    output = output.lower()
    if "ios software" in output or "cisco ios" in output:
        return "cisco_ios"
    if "nx-os" in output:
        return "cisco_nxos"
    if "arista" in output:
        return "arista_eos"
    if "junos" in output:
        return "juniper_junos"
    return None


def get_hostname(vendor, conn):
    if vendor in ["cisco_ios", "cisco_nxos", "arista_eos"]:
        output = conn.send_command("show running-config | include hostname")
        match = re.search(r"hostname\s+(\S+)", output)
        if match:
            return match.group(1)

    elif vendor == "juniper_junos":
        output = conn.send_command("show configuration system host-name")
        match = re.search(r"host-name\s+(\S+)", output)
        if match:
            return match.group(1).replace(";", "")

    return None  # fallback later


COMMANDS = {
    "cisco_ios": {
        "interfaces": "show ip interface brief",
        "config": "show running-config"
    },
    "cisco_nxos": {
        "interfaces": "show ip interface brief",
        "config": "show running-config"
    },
    "arista_eos": {
        "interfaces": "show ip interface brief",
        "config": "show running-config"
    },
    "juniper_junos": {
        "interfaces": "show interfaces terse",
        "config": "show configuration | display set"
    }
}


def parse_interfaces(vendor, output):
    interfaces = []
    for line in output.splitlines():
        parts = line.split()

        if vendor in ["cisco_ios", "cisco_nxos", "arista_eos"]:
            if len(parts) >= 6 and "Interface" not in line:
                interfaces.append({
                    "interface": parts[0],
                    "ip_address": parts[1],
                    "status": parts[-2],
                    "protocol": parts[-1]
                })

        elif vendor == "juniper_junos":
            if len(parts) >= 3 and "." not in parts[0]:
                interfaces.append({
                    "interface": parts[0],
                    "status": parts[1],
                    "protocol": parts[2]
                })

    return interfaces


def get_device_data(host, username, password):
    try:
        print(f"[OK] Connecting to {host}")
        conn = ConnectHandler(
            host=host,
            username=username,
            password=password,
            device_type="autodetect"
        )

        # Detect vendor
        ver_output = conn.send_command("show version")
        vendor = detect_vendor(ver_output)

        if vendor is None:
            raise Exception("Unknown/Unsupported vendor")

        print(f"[INFO] Vendor Detected → {vendor}")

        # Detect hostname
        hostname = get_hostname(vendor, conn)
        if not hostname:
            hostname = host.replace(".", "_")  # fallback naming
        print(f"[INFO] Hostname Detected → {hostname}")

        # Fetch interface and config outputs
        iface_output = conn.send_command(COMMANDS[vendor]["interfaces"])
        conf_output = conn.send_command(COMMANDS[vendor]["config"])

        conn.disconnect()

        result = {
            "hostname": hostname,
            "host": host,
            "vendor": vendor,
            "interfaces": parse_interfaces(vendor, iface_output),
            "configuration": [
                line.strip() for line in conf_output.splitlines()
                if line.strip()
            ]
        }

        # Save JSON using hostname
        filename = f"{hostname}.json"
        with open(filename, "w") as f:
            json.dump(result, f, indent=4)

        print(f"[SAVED] → {filename}")
        return result

    except Exception as e:
        print(f"[ERROR] {host} → {e}")
        return None


# ---------- TEST INPUTS -------------
if __name__ == "__main__":
    get_device_data(
        host="192.168.1.1",
        username="netkode",
        password="netkode"
    )
