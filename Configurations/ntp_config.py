from netmiko import SSHDetect, ConnectHandler

USERNAME = "netkode"
PASSWORD = "netkode"

def detect_device(ip):
    try:
        detector = SSHDetect(
            host=ip,
            username=USERNAME,
            password=PASSWORD,
        )
        dev_type = detector.autodetect()
        print(f"[INFO] Autodetected: {dev_type}")
        return dev_type
    except Exception as e:
        print(f"[ERROR] Autodetect failed: {e}")
        return None


def get_ntp_commands(device_type, version_output):
    ntp_servers = ["1.1.1.1", "8.8.8.8"]

    if "nxos" in device_type:
        if "management" in version_output.lower():
            return [f"ntp server {s} use-vrf management" for s in ntp_servers]
        return [f"ntp server {s}" for s in ntp_servers]

    elif "ios" in device_type:
        return [f"ntp server {s}" for s in ntp_servers]

    elif "eos" in device_type:
        return [f"ntp server {s}" for s in ntp_servers]

    elif "juniper" in device_type:
        return [f"set system ntp server {s}" for s in ntp_servers]

    else:
        raise ValueError(f"Unsupported vendor: {device_type}")


def ntp_exists(conn):
    try:
        out = conn.send_command("show run | i ntp")
    except:
        out = conn.send_command("show configuration | match ntp")
    return "ntp server" in out.lower()


def configure_ntp(ip):

    print(f"\n===== Connecting to {ip} =====")
    device_type = detect_device(ip)
    if not device_type:
        return

    try:
        conn = ConnectHandler(
            device_type=device_type,
            host=ip,
            username=USERNAME,
            password=PASSWORD
        )
        conn.enable()

        version_output = conn.send_command("show version")

        if ntp_exists(conn):
            print("[SKIPPED] NTP already configured")
            conn.disconnect()
            return

        commands = get_ntp_commands(device_type, version_output)

        print("[INFO] Applying NTP Configuration...")
        response = conn.send_config_set(commands)
        print(response)

        try:
            conn.save_config()
        except:
            print("[INFO] Save config not supported")

        conn.disconnect()
        print("[SUCCESS] NTP Config Applied")
    except Exception as e:
        print(f"[ERROR] Failed for {ip}: {e}")


if __name__ == "__main__":
    router_ip = "192.168.1.1"
    configure_ntp(router_ip)
