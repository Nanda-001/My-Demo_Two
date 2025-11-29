from netmiko import ConnectHandler, SSHDetect
import re
import json

def get_device_type(ip, username, password):
    """Autodetect vendor / device type via SSH detection"""
    try:
        guess = SSHDetect(
            device_type="autodetect",
            host=ip,
            username=username,
            password=password
        )
        detected = guess.autodetect()
        return detected
    except Exception as e:
        print(f"[ERROR] Unable to detect device type for {ip}: {str(e)}")
        return None


def is_nat_configured(output):
    """Check for NAT config presence"""
    nat_patterns = [
        r"ip nat inside",
        r"ip nat outside",
        r"nat-control",
        r"object-network .* nat"
    ]
    for pattern in nat_patterns:
        if re.search(pattern, output, re.IGNORECASE):
            return True
    return False


def apply_nat_config(ip, username, password):
    """Main NAT configuration function"""
    print(f"\n[INFO] Connecting to {ip}...")

    detected_type = get_device_type(ip, username, password)
    if not detected_type:
        return

    device = {
        "device_type": detected_type,
        "host": ip,
        "username": username,
        "password": password,
    }

    try:
        ssh = ConnectHandler(**device)
        config_output = ssh.send_command("show running-config")

        if is_nat_configured(config_output):
            print(f"[SKIP] NAT already configured on {ip}")
            ssh.disconnect()
            return

        print(f"[OK] Device type detected → {detected_type}")

        # NAT configurations based on vendor detection
        if "cisco_ios" in detected_type:
            nat_commands = [
                "ip access-list standard NAT_ACL",
                "permit 192.168.0.0 0.0.0.255",
                "interface GigabitEthernet0/0",
                "ip nat inside",
                "interface GigabitEthernet0/1",
                "ip nat outside",
                "ip nat inside source list NAT_ACL interface GigabitEthernet0/1 overload"
            ]

        elif "cisco_nxos" in detected_type:
            nat_commands = [
                "feature nat",
                "ip access-list NAT_ACL",
                "permit 192.168.0.0/24",
                "interface Ethernet1/1",
                "ip nat inside",
                "interface Ethernet1/2",
                "ip nat outside",
                "ip nat source list NAT_ACL interface Ethernet1/2 overload"
            ]

        elif "cisco_asa" in detected_type:
            nat_commands = [
                "object network INSIDE-NET",
                "subnet 192.168.0.0 255.255.255.0",
                "nat (inside,outside) dynamic interface"
            ]

        else:
            print(f"[WARN] NAT template not defined for {detected_type}")
            ssh.disconnect()
            return

        print(f"[CONFIG] Applying NAT on {ip}")
        ssh.send_config_set(nat_commands)
        ssh.save_config()
        print(f"[SUCCESS] NAT applied successfully on {ip}")

        ssh.disconnect()

    except Exception as e:
        print(f"[ERROR] Failed on {ip}: {str(e)}")


# Example Execution
if __name__ == "__main__":
    devices = ["192.168.1.1", "192.168.2.1"]  # Add dynamically
    username = "netkode"
    password = "netkode"

    for ip in devices:
        apply_nat_config(ip, username, password)
