from netmiko import SSHDetect, ConnectHandler
import re

USERNAME = "netkode"
PASSWORD = "netkode"


# -----------------------------
# Auto-detect vendor (dynamic)
# -----------------------------
def detect_vendor(ip):
    try:
        guesser = SSHDetect(
            device_type="autodetect",
            host=ip,
            username=USERNAME,
            password=PASSWORD
        )
        vendor = guesser.autodetect()
        print(f"[+] Auto-detected vendor: {vendor}")
        return vendor
    except Exception as e:
        print(f"[ERROR] Vendor detection failed: {e}")
        return None


# ----------------------------------------
# Detect interfaces automatically (ANY OS)
# ----------------------------------------
def get_interfaces(conn):
    try:
        # Try Cisco way
        output = conn.send_command("show ip interface brief | incl up|UP")
        interfaces = re.findall(r"(\S+)\s+[\d\.]+", output)

        # Try Juniper way
        if not interfaces:
            output = conn.send_command("show interfaces terse | match up")
            interfaces = re.findall(r"(\S+)", output)

        # Try Arista way
        if not interfaces:
            output = conn.send_command("show interfaces status")
            interfaces = re.findall(r"^(\S+)\s+", output, re.MULTILINE)

        print(f"[+] Interfaces detected: {interfaces}")
        return interfaces

    except Exception as e:
        print(f"[ERROR] Interface detection error: {e}")
        return []


# -----------------------------------------------
# Detect what QoS features are supported (dynamic)
# -----------------------------------------------
def detect_qos_capabilities(config):
    return {
        "class_map": "class-map" in config,
        "policy_map": "policy-map" in config,
        "service_policy": "service-policy" in config,
        "mls_qos": "mls qos" in config,
        "juniper": "class-of-service" in config,
        "arista": "traffic class" in config,
    }


# -----------------------------------------
# Check if QoS already exists (dynamic)
# -----------------------------------------
def is_qos_configured(config):
    patterns = [
        r"class-map",
        r"policy-map",
        r"service-policy",
        r"qos",
        r"mls qos",
        r"traffic class",
        r"priority",
    ]
    for p in patterns:
        if re.search(p, config, re.IGNORECASE):
            return True
    return False


# -----------------------------------------------------
# Create QoS commands dynamically based on capabilities
# -----------------------------------------------------
def generate_qos_cmds(cap, interface):
    cmds = []

    # Cisco IOS / NX-OS (auto)
    if cap["class_map"] and cap["policy_map"]:
        cmds = [
            "class-map match-any AUTO-VOICE",
            "match dscp ef",
            "policy-map AUTO-QOS",
            "class AUTO-VOICE",
            "priority percent 30",
            f"interface {interface}",
            "service-policy output AUTO-QOS"
        ]

    # Older Cisco Catalyst (auto)
    elif cap["mls_qos"]:
        cmds = [
            "mls qos",
            "mls qos map cos-dscp 0 8 16 24 32 46 48 56"
        ]

    # Juniper (auto)
    elif cap["juniper"]:
        cmds = [
            "set class-of-service forwarding-classes expedited-forwarding",
            f"set class-of-service interfaces {interface} unit 0 classifiers dscp 46"
        ]

    # Arista EOS (auto)
    elif cap["arista"]:
        cmds = [
            "class-map AUTO-VOICE match ip dscp ef",
            "policy-map AUTO-QOS",
            "class AUTO-VOICE",
            "priority level 1",
            f"interface {interface}",
            "service-policy output AUTO-QOS"
        ]

    return cmds


# -----------------------------------
# MAIN FUNCTION — Fully Dynamic QoS
# -----------------------------------
def configure_qos(ip):
    try:
        vendor = detect_vendor(ip)
        if not vendor:
            print("[STOP] Vendor auto-detection failed.")
            return

        conn = ConnectHandler(
            device_type=vendor,
            host=ip,
            username=USERNAME,
            password=PASSWORD
        )
        conn.enable()

        running = conn.send_command("show running-config")

        # Skip if QoS already exists
        if is_qos_configured(running):
            print(f"[SKIP] QoS already configured on {ip}")
            conn.disconnect()
            return

        interfaces = get_interfaces(conn)
        if not interfaces:
            print("[ERROR] No interfaces detected.")
            conn.disconnect()
            return

        target_intf = interfaces[0]           # Automatically choose 1st interface
        print(f"[+] Auto-selected interface: {target_intf}")

        caps = detect_qos_capabilities(running)
        print(f"[+] QoS capabilities detected: {caps}")

        cmds = generate_qos_cmds(caps, target_intf)
        if not cmds:
            print("[ERROR] No QoS feature supported on this device.")
            conn.disconnect()
            return

        print(f"[+] Applying dynamic QoS on {target_intf}...")
        conn.send_config_set(cmds)

        print("[SUCCESS] Dynamic QoS configured successfully!")

        conn.disconnect()

    except Exception as e:
        print(f"[ERROR] Failure on {ip}: {e}")


# --------------------------
# SINGLE DEVICE EXECUTION
# --------------------------
if __name__ == "__main__":
    ip = "92.168.1.1"
    configure_qos(ip)
