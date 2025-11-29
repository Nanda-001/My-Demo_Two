from flask import Flask, request, jsonify
from inventory import discover, device_inventory, visited, START_IP
from device_conf import get_device_data

app = Flask(__name__)

def reset_globals():
    visited.clear()
    device_inventory.clear()

@app.route("/discover", methods=["GET"])
def discover_api():
    reset_globals()
    try:
        discover(START_IP)
    except Exception as e:
        return jsonify({"status": "failed", "error": str(e)}), 500

    return jsonify({
        "status": "success",
        "devices": list(device_inventory.values())
    })
@app.route("/get-device-data", methods=["POST"])
def api_get_device_data():
    data = request.get_json()

    # Required fields
    host = data.get("host")
    username = data.get("username")
    password = data.get("password")

    if not host or not username or not password:
        return jsonify({
            "error": "Fields 'host', 'username', and 'password' are required."
        }), 400

    try:
        result = get_device_data(host, username, password)

        if result is None:
            return jsonify({"status": "failed", "error": "Device connection failed"}), 500

        return jsonify({"status": "success", "device": result})

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
