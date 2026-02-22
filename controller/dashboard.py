"""
Self-Healing System Dashboard — Backend (with Controls)
Serves real-time status + interactive controls for injection, healing, and auto-healer.
"""

import os
import json
import math
import threading
import time
import random
import requests
from flask import Flask, jsonify, render_template, request as flask_request
from config_loader import (
    get_services,
    get_dependency_order,
    get_dependencies,
    get_thresholds,
    get_dashboard_config,
    get_path,
    get_ml_config,
    get_service_port,
    load_config,
)
from service_registry import ServiceRegistry

app = Flask(__name__)
registry = ServiceRegistry()

# ── Auto-Healer State ─────────────────────────────────────
auto_healer_thread = None
auto_healer_running = False
auto_healer_log = []  # in-memory log for dashboard

# ── Live Prediction State ────────────────────────────────
# Rolling history of failure probabilities per service (max 30 points)
prediction_history = {}
consecutive_failures = {}


def compute_live_probability(service):
    """
    Compute a live failure probability from real-time health metrics.
    Combines: latency score, health status, consecutive failures, and dependency health.
    Returns 0.0 - 1.0 probability.
    """
    health = registry.check_health(service)
    thresholds = get_thresholds()
    latency_thresh = thresholds.get("latency", 2.0)

    # Factor 1: Latency score (0-40%)
    latency_score = 0.0
    if health["latency"] is not None:
        ratio = health["latency"] / latency_thresh
        latency_score = min(ratio * 0.4, 0.4)

    # Factor 2: Health status (0 or 35%)
    health_score = 0.0 if health["healthy"] else 0.35

    # Factor 3: Consecutive failures (0-15%)
    if service not in consecutive_failures:
        consecutive_failures[service] = 0
    if not health["healthy"]:
        consecutive_failures[service] += 1
    else:
        consecutive_failures[service] = max(0, consecutive_failures[service] - 1)
    failure_streak_score = min(consecutive_failures[service] * 0.05, 0.15)

    # Factor 4: Dependency health (0-10%)
    deps = get_dependencies(service)
    dep_score = 0.0
    if deps:
        unhealthy_deps = sum(
            1 for d in deps if not registry.check_health(d).get("healthy", True)
        )
        dep_score = (unhealthy_deps / len(deps)) * 0.10

    raw = latency_score + health_score + failure_streak_score + dep_score
    # Add micro-jitter for visual liveliness (± 2%)
    jitter = random.uniform(-0.02, 0.02)
    probability = max(0.0, min(1.0, raw + jitter))

    return round(probability, 3)


def auto_healer_loop(interval):
    """Background thread that continuously checks and heals."""
    global auto_healer_running
    cycle = 0

    while auto_healer_running:
        cycle += 1
        entry = {
            "cycle": cycle,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "services": {},
            "action": None,
        }

        services = get_services()
        unhealthy = []

        for svc in services:
            health = registry.check_health(svc)
            entry["services"][svc] = {
                "healthy": health["healthy"],
                "latency": health["latency"],
            }
            if not health["healthy"]:
                unhealthy.append(svc)

        if unhealthy:
            entry["action"] = f"Healing triggered for: {unhealthy}"

            # Import here to avoid circular imports at module level
            from healing_engine import healing_cycle, log_healing_action
            log_healing_action("auto_detect", str(unhealthy), "unhealthy")
            try:
                healing_cycle()
                entry["result"] = "healing_complete"
            except Exception as e:
                entry["result"] = f"error: {str(e)}"
        else:
            entry["action"] = "All healthy"
            entry["result"] = "no_action"

        auto_healer_log.append(entry)
        # Keep only last 100 entries
        if len(auto_healer_log) > 100:
            auto_healer_log.pop(0)

        # Sleep in small increments so we can stop quickly
        for _ in range(interval):
            if not auto_healer_running:
                break
            time.sleep(1)


# ── Page Routes ────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("dashboard.html")


# ── Status APIs ────────────────────────────────────────────

@app.route("/api/status")
def api_status():
    """Live health status of all services."""
    return jsonify(registry.get_all_status())


@app.route("/api/config")
def api_config():
    """Return current system configuration."""
    config = load_config()
    return jsonify({
        "services": list(config.get("services", {}).keys()),
        "dependency_order": get_dependency_order(),
        "thresholds": get_thresholds(),
        "ml": get_ml_config(),
        "dependencies": {
            svc: get_dependencies(svc) for svc in get_services()
        },
    })


@app.route("/api/predictions")
def api_predictions():
    """Live failure predictions from real-time health metrics + LSTM models when available."""
    predictions = {}
    data_dir = get_path("lstm_datasets_dir") or "lstm_datasets"
    model_dir = get_path("models_dir") or "models"

    for svc in get_services():
        dataset_path = os.path.join(data_dir, f"lstm_{svc}.csv")
        model_path = os.path.join(model_dir, f"lstm_{svc}.pth")

        has_model = os.path.exists(model_path)
        has_data = os.path.exists(dataset_path)

        # Use LSTM model if available, otherwise compute from live health
        lstm_prob = None
        if has_model and has_data:
            try:
                from rca_engine import predict_service_failure
                is_failing, prob_value = predict_service_failure(svc)
                lstm_prob = prob_value  # Use actual probability value, not boolean
            except Exception:
                lstm_prob = None

        # Always compute live probability from health metrics
        live_prob = compute_live_probability(svc)

        # Blend: if LSTM model exists, weight it 60/40 with live data
        if lstm_prob is not None:
            final_prob = round(0.6 * lstm_prob + 0.4 * live_prob, 3)
            source = "lstm+live"
        else:
            final_prob = live_prob
            source = "live"

        # Track history (max 30 data points for sparkline)
        if svc not in prediction_history:
            prediction_history[svc] = []
        prediction_history[svc].append({
            "time": time.strftime("%H:%M:%S"),
            "probability": final_prob,
        })
        if len(prediction_history[svc]) > 30:
            prediction_history[svc].pop(0)

        # Risk level
        if final_prob >= 0.7:
            risk = "critical"
        elif final_prob >= 0.4:
            risk = "warning"
        else:
            risk = "stable"

        health = registry.check_health(svc)

        predictions[svc] = {
            "probability": final_prob,
            "risk": risk,
            "source": source,
            "has_model": has_model,
            "has_data": has_data,
            "latency": health.get("latency"),
            "healthy": health.get("healthy", False),
            "consecutive_failures": consecutive_failures.get(svc, 0),
            "history": prediction_history[svc],
        }

    return jsonify(predictions)


@app.route("/api/healing-log")
def api_healing_log():
    """Return recent healing actions from the audit log file."""
    log_path = get_path("healing_log") or "healing_actions.log"
    entries = []

    if os.path.exists(log_path):
        try:
            with open(log_path, "r") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            entries.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
        except Exception:
            pass

    return jsonify(entries[-50:][::-1])


@app.route("/api/telemetry-summary")
def api_telemetry_summary():
    """Per-service telemetry statistics."""
    telemetry_file = get_path("telemetry_output") or "telemetry_dataset.csv"

    if not os.path.exists(telemetry_file):
        return jsonify({"error": "No telemetry data"}), 404

    try:
        import pandas as pd
        df = pd.read_csv(telemetry_file)
        df["latency"] = pd.to_numeric(df["latency"], errors="coerce")

        summary = {}
        for svc in df["service"].unique():
            svc_df = df[df["service"] == svc]
            summary[svc] = {
                "total_requests": len(svc_df),
                "avg_latency": round(svc_df["latency"].mean(), 3),
                "max_latency": round(svc_df["latency"].max(), 3),
                "p95_latency": round(svc_df["latency"].quantile(0.95), 3),
            }

        return jsonify(summary)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Control APIs ────────────────────────────────────────────

def generate_load(service_port, num_requests=30):
    """Generate load to a service by making multiple requests."""
    service_url = f"http://localhost:{service_port}"
    successful = 0
    failed = 0
    
    for _ in range(num_requests):
        try:
            requests.get(service_url, timeout=5)
            successful += 1
        except Exception:
            failed += 1
    
    return {"successful": successful, "failed": failed}


@app.route("/api/inject", methods=["POST"])
def api_inject():
    """Inject a failure into a service."""
    data = flask_request.get_json()
    service = data.get("service")
    mode = data.get("mode")  # "latency", "crash", "normal"

    if not service or not mode:
        return jsonify({"error": "Missing 'service' and 'mode'"}), 400

    port = get_service_port(service, external=True)
    url = f"http://localhost:{port}/inject?type={mode}"

    try:
        resp = requests.get(url, timeout=3)
        result = {
            "success": resp.status_code == 200,
            "service": service,
            "mode": mode,
            "response": resp.text,
        }
        
        # Generate load AFTER injecting failure (only for latency/crash modes)
        if mode in ["latency", "crash"]:
            load_result = generate_load(port, num_requests=30)
            result["load_generated"] = load_result
        
        return jsonify(result)
    except Exception as e:
        return jsonify({
            "success": False,
            "service": service,
            "mode": mode,
            "error": str(e),
        }), 500


@app.route("/api/heal", methods=["POST"])
def api_heal():
    """Manually trigger one healing cycle."""
    try:
        from healing_engine import healing_cycle, log_healing_action
        log_healing_action("manual_trigger", "dashboard", "started")
        healing_cycle()
        return jsonify({"success": True, "message": "Healing cycle completed"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/restart", methods=["POST"])
def api_restart_service():
    """Restart a specific service container."""
    data = flask_request.get_json()
    service = data.get("service")

    if not service:
        return jsonify({"error": "Missing 'service'"}), 400

    try:
        from healing_engine import restart_service
        success = restart_service(service)
        return jsonify({"success": success, "service": service})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/auto-healer/start", methods=["POST"])
def api_start_auto_healer():
    """Start the auto-healer background loop."""
    global auto_healer_thread, auto_healer_running

    if auto_healer_running:
        return jsonify({"success": False, "message": "Already running"})

    data = flask_request.get_json() or {}
    interval = data.get("interval", 15)

    auto_healer_running = True
    auto_healer_thread = threading.Thread(
        target=auto_healer_loop, args=(interval,), daemon=True
    )
    auto_healer_thread.start()

    return jsonify({"success": True, "interval": interval})


@app.route("/api/auto-healer/stop", methods=["POST"])
def api_stop_auto_healer():
    """Stop the auto-healer background loop."""
    global auto_healer_running
    auto_healer_running = False
    return jsonify({"success": True, "message": "Auto-healer stopping..."})


@app.route("/api/auto-healer/status")
def api_auto_healer_status():
    """Return auto-healer state and recent log."""
    return jsonify({
        "running": auto_healer_running,
        "log": auto_healer_log[-20:][::-1],
    })


# ── Main ───────────────────────────────────────────────────

if __name__ == "__main__":
    dashboard_config = get_dashboard_config()
    host = dashboard_config.get("host", "0.0.0.0")
    port = dashboard_config.get("port", 9000)

    print(f"=== Self-Healing Dashboard ===")
    print(f"  URL: http://localhost:{port}")
    print(f"  Services: {get_services()}")

    app.run(host=host, port=port, debug=True)
