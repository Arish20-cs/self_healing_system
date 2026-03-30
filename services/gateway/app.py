"""
Gateway Service — Dynamic Version
Uses environment variables for service URLs and structured JSON logging.
"""

from flask import Flask, request, jsonify
import requests
import time
import uuid
import logging
import os
import json

app = Flask(__name__)

# ── Dynamic Config from Environment ────────────────────────
SERVICE_NAME = os.getenv("SERVICE_NAME", "gateway")
AUTH_URL = os.getenv("AUTH_URL", "http://auth:5000")
PAYMENT_URL = os.getenv("PAYMENT_URL", "http://payment:5000")
LOG_DIR = os.getenv("LOG_DIR", "/logs")
FAILURE_LATENCY_SECONDS = float(os.getenv("FAILURE_LATENCY_SECONDS", "4"))
UPSTREAM_TIMEOUT_SECONDS = float(os.getenv("UPSTREAM_TIMEOUT_SECONDS", "3"))
FAILURE_MODES = tuple(
    m.strip() for m in os.getenv("FAILURE_MODES", "latency,crash,normal").split(",") if m.strip()
)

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
    trace_id = str(uuid.uuid4())
    headers = {"Trace-ID": trace_id}

    if FAILURE_MODE == "latency":
        time.sleep(FAILURE_LATENCY_SECONDS)

    if FAILURE_MODE == "crash":
        logger.warning(f"trace={trace_id} | status=crash | SIMULATED CRASH")
        os._exit(1)

    # Dynamic upstream calls using env vars
    try:
        auth_response = requests.get(AUTH_URL, headers=headers, timeout=UPSTREAM_TIMEOUT_SECONDS).text
        auth_status = "200"
    except Exception:
        auth_response = "Auth Unavailable"
        auth_status = "500"

    try:
        payment_response = requests.get(PAYMENT_URL, headers=headers, timeout=UPSTREAM_TIMEOUT_SECONDS).text
        payment_status = "200"
    except Exception:
        payment_response = "Payment Unavailable"
        payment_status = "500"

    latency = round(time.time() - start, 3)

    logger.info(
        f"trace={trace_id} | latency={latency} | status=200 | auth_status={auth_status} | payment_status={payment_status}"
    )

    return f"Trace={trace_id} | [{auth_response}] | [{payment_response}] | latency={latency}s"


@app.route("/inject")
def inject():
    """Inject failure modes for testing the healing system."""
    global FAILURE_MODE
    mode = request.args.get("type")
    valid_modes = list(FAILURE_MODES)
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
        time.sleep(FAILURE_LATENCY_SECONDS)
    return jsonify({"status": "healthy", "service": SERVICE_NAME}), 200


@app.route("/status")
def status():
    """Service metadata endpoint for dashboard."""
    return jsonify({
        "service": SERVICE_NAME,
        "failure_mode": FAILURE_MODE or "normal",
        "upstreams": {
            "auth": AUTH_URL,
            "payment": PAYMENT_URL,
        },
        "log_dir": LOG_DIR,
    }), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"Starting {SERVICE_NAME} on port {port}")
    app.run(host="0.0.0.0", port=port)
