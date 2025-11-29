from flask import Flask, jsonify
from inventory import discover, device_inventory, visited, START_IP

app = Flask(__name__)

# ---------------------------------------------------------
# Reset before every API call
# ---------------------------------------------------------
def reset_state():
    visited.clear()
    device_inventory.clear()


# ---------------------------------------------------------
# GET /discover
# ---------------------------------------------------------
@app.route("/discover", methods=["GET"])
def run_discovery():
    reset_state()

    try:
        discover(START_IP)
    except Exception as e:
        return jsonify({"status": "failed", "error": str(e)}), 500

    return jsonify({
        "status": "success",
        "devices": device_inventory
    })


# ---------------------------------------------------------
# Run Flask API
# ---------------------------------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
