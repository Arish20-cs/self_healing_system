"""
Healing Engine — Dynamic Version
Config-driven healing with retry strategies, cascade restart, and audit logging.
"""

import subprocess
import time
import json
from datetime import datetime
from rca_engine import predict_service_failure, find_root_cause
from service_registry import ServiceRegistry
from config_loader import (
    get_services,
    get_dependency_order,
    get_dependencies,
    get_threshold,
    get_thresholds,
    get_path,
)

print("=== Dynamic Healing Engine ===")

COOLDOWN = get_threshold("cooldown_seconds") or 10
MAX_RETRIES = get_threshold("max_retries") or 3
HEALING_LOG = get_path("healing_log") or "healing_actions.log"
registry = ServiceRegistry()
consecutive_failures = {}


def log_healing_action(action, service, result, details=""):
    """Append a healing action to the audit log."""
    entry = {
        "timestamp": datetime.now().isoformat(),
        "action": action,
        "service": service,
        "result": result,
        "details": details,
    }

    try:
        with open(HEALING_LOG, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as e:
        print(f"  ⚠ Failed to write healing log: {e}")


def restart_service(service_name):
    """Restart a Docker container for the given service."""
    print(f"\n  🔄 Restarting: {service_name}")
    try:
        subprocess.run(["docker", "restart", service_name], check=True, timeout=30)
        print(f"  ✅ {service_name} restarted successfully.")
        log_healing_action("restart", service_name, "success")
        return True
    except subprocess.TimeoutExpired:
        print(f"  ❌ {service_name} restart timed out.")
        log_healing_action("restart", service_name, "timeout")
        return False
    except Exception as e:
        print(f"  ❌ Failed to restart {service_name}: {e}")
        log_healing_action("restart", service_name, "failed", str(e))
        return False


def cascade_restart(root_service):
    """
    Restart a service and all its dependents in dependency order.
    E.g., if 'database' is root → restart database, then payment, then gateway.
    """
    dependency_order = get_dependency_order()

    # Find the index of root in the order
    if root_service not in dependency_order:
        print(f"  ⚠ {root_service} not in dependency order")
        return restart_service(root_service)

    root_idx = dependency_order.index(root_service)

    # Restart root and everything that depends on it (comes after it in order)
    restart_chain = dependency_order[root_idx:]
    print(f"\n  📋 Cascade restart chain: {restart_chain}")

    all_success = True
    for svc in restart_chain:
        success = restart_service(svc)
        if not success:
            all_success = False
        time.sleep(2)  # Small delay between cascading restarts

    return all_success


def get_failing_services():
    """Check all configured services for predicted failures using live health metrics."""
    services = get_services()
    failing = []
    thresholds = get_thresholds()
    latency_thresh = thresholds.get("latency", 2.0)
    failure_prob_thresh = thresholds.get("failure_probability", 0.7)

    print("\n--- Checking Service Health ---")

    for service in services:
        health = registry.check_health(service)
        
        # Check 1: Live latency exceeds threshold
        if health["latency"] is not None and health["latency"] > latency_thresh:
            print(f"  ❌ {service}: FAILING (latency {health['latency']}s > {latency_thresh}s)")
            failing.append(service)
            continue
        
        # Check 2: Health endpoint is down
        if not health["healthy"]:
            print(f"  ❌ {service}: FAILING (unhealthy endpoint)")
            failing.append(service)
            continue
        
        # Check 3: LSTM model prediction exceeds threshold
        is_failing, prob = predict_service_failure(service)
        if is_failing:
            print(f"  ❌ {service}: FAILING (prob={prob:.4f} > {failure_prob_thresh})")
            failing.append(service)
            continue
        
        # Service is healthy
        print(f"  ✅ {service}: healthy (latency={health['latency']}s, lstm_prob={prob:.4f})")

    return failing


def healing_cycle():
    """Run a complete healing cycle with retries."""
    print(f"\n  Config: cooldown={COOLDOWN}s, max_retries={MAX_RETRIES}")

    for attempt in range(1, MAX_RETRIES + 1):
        print(f"\n{'='*40}")
        print(f"  Healing Attempt {attempt}/{MAX_RETRIES}")
        print(f"{'='*40}")

        failing_services = get_failing_services()

        if not failing_services:
            print("\n  ✅ System Healthy. No healing required.")
            log_healing_action("check", "all", "healthy")
            return

        root = find_root_cause(failing_services)

        if root:
            print(f"\n  🔍 Root Cause: {root}")
            log_healing_action("rca", root, "identified", f"failing: {failing_services}")

            cascade_restart(root)

            print(f"\n  ⏳ Cooldown for {COOLDOWN}s...")
            time.sleep(COOLDOWN)

            # Recheck
            print("\n  🔄 Rechecking system state...")
            new_failures = get_failing_services()

            if not new_failures:
                print("\n  ✅ System stabilized after healing!")
                log_healing_action("heal", root, "stabilized")
                return
            else:
                print(f"\n  ⚠ Failures persist: {new_failures}")
                log_healing_action("heal", root, "partial", f"remaining: {new_failures}")
        else:
            print("\n  ⚠ No root cause identified.")
            log_healing_action("rca", "unknown", "no_root_cause")
            break

    print(f"\n  ❌ Max retries ({MAX_RETRIES}) exhausted. Manual intervention needed.")
    log_healing_action("heal", "system", "exhausted", f"after {MAX_RETRIES} attempts")


if __name__ == "__main__":
    healing_cycle()
