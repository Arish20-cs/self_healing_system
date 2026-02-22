"""
Payment Service — Dynamic Version
Uses environment variables for database URL and service configuration.
"""

from flask import Flask, request, jsonify
import requests
import time
import random
import logging
import os

app = Flask(__name__)

# ── Dynamic Config from Environment ────────────────────────
SERVICE_NAME = os.getenv("SERVICE_NAME", "payment")
DATABASE_URL = os.getenv("DATABASE_URL", "http://database:5000")
LOG_DIR = os.getenv("LOG_DIR", "/logs")

os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    filename=f"{LOG_DIR}/{SERVICE_NAME}.log",
    level=logging.INFO,
    format="%(asctime)s | service=%(name)s | %(message)s"
)
logger = logging.getLogger(SERVICE_NAME)

FAILURE_MODE = None


@app.route("/")
def home():
    global FAILURE_MODE
    start = time.time()
    trace_id = request.headers.get("Trace-ID", "NO_TRACE")
    headers = {"Trace-ID": trace_id}

    if FAILURE_MODE == "latency":
        time.sleep(4)

    if FAILURE_MODE == "crash":
        logger.warning(f"trace={trace_id} | status=crash | SIMULATED CRASH")
        os._exit(1)

    try:
        if random.random() < 0.2:
            time.sleep(1)

        db_response = requests.get(DATABASE_URL, headers=headers, timeout=3).text
        db_status = "200"
    except Exception:
        db_response = "Database Unavailable"
        db_status = "500"

    latency = round(time.time() - start, 3)

    logger.info(f"trace={trace_id} | latency={latency} | status=200 | db_status={db_status}")

    return f"Payment → {db_response} | Trace={trace_id} | latency={latency}s"


@app.route("/inject")
def inject():
    """Inject failure modes for testing the healing system."""
    global FAILURE_MODE
    mode = request.args.get("type")
    valid_modes = ["latency", "crash", "normal"]
    if mode in valid_modes:
        FAILURE_MODE = None if mode == "normal" else mode
        logger.warning(f"Failure mode changed to: {mode}")
        return jsonify({"mode": mode, "service": SERVICE_NAME}), 200
    return jsonify({"error": "Invalid mode", "valid": valid_modes}), 400


@app.route("/health")
def health():
    global FAILURE_MODE
    # Apply latency to health check so registry can detect it
    if FAILURE_MODE == "latency":
        time.sleep(4)
    return jsonify({"status": "healthy", "service": SERVICE_NAME}), 200


@app.route("/status")
def status():
    return jsonify({
        "service": SERVICE_NAME,
        "failure_mode": FAILURE_MODE or "normal",
        "upstreams": {"database": DATABASE_URL},
        "log_dir": LOG_DIR,
    }), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"Starting {SERVICE_NAME} on port {port}")
    app.run(host="0.0.0.0", port=port)
