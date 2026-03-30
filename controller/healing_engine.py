"""
Healing Engine - Dynamic Version
Config-driven healing with retry strategies, RCA-first actions, cascade restart, and audit logging.
"""

import json
import subprocess
import time
from datetime import datetime

from config_loader import (
    get_dependency_order,
    get_path,
    get_services,
    get_threshold,
    get_thresholds,
    load_config,
)
from rca_engine import find_root_cause, predict_service_failure
from service_registry import ServiceRegistry

print("=== Dynamic Healing Engine ===")

COOLDOWN = get_threshold("cooldown_seconds") or 10
MAX_RETRIES = get_threshold("max_retries") or 3
HEALING_LOG = get_path("healing_log") or "healing_actions.log"
registry = ServiceRegistry()


def get_healing_policy():
    """Load optional healing policy from config with safe defaults."""
    cfg = load_config()
    policy = cfg.get("healing_policy", {})
    return {
        "latency_first_actions": policy.get(
            "latency_first_actions", ["reset_bandwidth", "scale_resources"]
        ),
        "predictive_first_actions": policy.get(
            "predictive_first_actions", ["scale_resources", "reset_bandwidth"]
        ),
        "default_cpu": str(policy.get("default_cpu", "1.0")),
        "default_memory": str(policy.get("default_memory", "768m")),
    }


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
        print(f"  Failed to write healing log: {e}")


def restart_service(service_name):
    """Restart a Docker container for the given service."""
    print(f"\n  Restarting: {service_name}")
    try:
        subprocess.run(["docker", "restart", service_name], check=True, timeout=30)
        print(f"  {service_name} restarted successfully.")
        log_healing_action("restart", service_name, "success")
        return True
    except subprocess.TimeoutExpired:
        print(f"  {service_name} restart timed out.")
        log_healing_action("restart", service_name, "timeout")
        return False
    except Exception as e:
        print(f"  Failed to restart {service_name}: {e}")
        log_healing_action("restart", service_name, "failed", str(e))
        return False


def scale_resources(service_name, cpu_limit, memory_limit):
    """Apply runtime CPU/memory limits to a service container."""
    print(f"\n  Scaling resources: {service_name} cpu={cpu_limit} mem={memory_limit}")
    cpu = str(cpu_limit).strip() if cpu_limit is not None else ""
    memory = str(memory_limit).strip().lower() if memory_limit is not None else ""

    attempts = []
    attempts.append(
        (
            "requested",
            ["docker", "update", "--cpus", cpu, "--memory", memory, service_name],
            cpu or "unchanged",
            memory or "unchanged",
        )
    )
    if memory:
        attempts.append(
            (
                "memory_swap_equal_memory",
                [
                    "docker",
                    "update",
                    "--cpus",
                    cpu,
                    "--memory",
                    memory,
                    "--memory-swap",
                    memory,
                    service_name,
                ],
                cpu or "unchanged",
                memory,
            )
        )
    if cpu and memory:
        attempts.append(
            (
                "cpu_only_fallback",
                ["docker", "update", "--cpus", cpu, service_name],
                cpu,
                "unchanged",
            )
        )

    tried = set()
    last_error = ""
    for strategy, cmd, applied_cpu, applied_memory in attempts:
        cmd_key = tuple(cmd)
        if cmd_key in tried:
            continue
        tried.add(cmd_key)

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
        if proc.returncode == 0:
            details = f"cpu={applied_cpu},memory={applied_memory},strategy={strategy}"
            log_healing_action("scale_resources", service_name, "success", details)
            return True

        msg = (proc.stderr or proc.stdout or "").strip()
        if msg:
            last_error = msg
        else:
            last_error = f"docker update failed (strategy={strategy}, exit={proc.returncode})"

    log_healing_action("scale_resources", service_name, "failed", last_error)
    return False


def reset_bandwidth_limit(service_name):
    """Clear tc shaping rules, if present."""
    print(f"\n  Resetting bandwidth policy: {service_name}")
    cmd = ["docker", "exec", service_name, "sh", "-c", "tc qdisc del dev eth0 root"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if proc.returncode == 0:
            log_healing_action("set_bandwidth", service_name, "reset", "cleared tc root qdisc")
            return True

        details = (proc.stderr or proc.stdout or "").strip()
        lower = details.lower()
        if "tc: not found" in lower or "not found" in lower:
            log_healing_action("set_bandwidth", service_name, "skipped", "tc_unavailable")
            return True
        if "no such file or directory" in lower or "no such process" in lower:
            log_healing_action("set_bandwidth", service_name, "reset", "no existing qdisc")
            return True

        log_healing_action(
            "set_bandwidth",
            service_name,
            "failed",
            details or f"tc reset failed (exit={proc.returncode})",
        )
        return False
    except Exception as e:
        details = str(e)
        lower = details.lower()
        if "no such file or directory" in lower or "no such process" in lower:
            log_healing_action("set_bandwidth", service_name, "reset", "no existing qdisc")
            return True
        if "not found" in lower:
            log_healing_action("set_bandwidth", service_name, "skipped", "tc_unavailable")
            return True
        log_healing_action("set_bandwidth", service_name, "failed", details)
        return False


def classify_root_issue(service_name):
    """
    Classify current root symptom to choose a first-line action.
    Returns: latency | down | predictive | unknown
    """
    health = registry.check_health(service_name)
    thresholds = get_thresholds()
    latency_thresh = thresholds.get("latency", 2.0)

    if not health.get("healthy", False):
        return "down"
    if health.get("latency") is not None and health["latency"] > latency_thresh:
        return "latency"

    is_failing, _ = predict_service_failure(service_name)
    if is_failing:
        return "predictive"
    return "unknown"


def try_pre_restart_actions(root_service):
    """
    Try one or more first-line actions derived from RCA symptom before restart.
    Returns True if any action executed successfully.
    """
    policy = get_healing_policy()
    issue = classify_root_issue(root_service)

    if issue == "down":
        log_healing_action("pre_restart", root_service, "skipped", "reason=service_down")
        return False

    if issue == "latency":
        actions = policy["latency_first_actions"]
    elif issue == "predictive":
        actions = policy["predictive_first_actions"]
    else:
        actions = policy["predictive_first_actions"]

    any_success = False
    for action in actions:
        if action == "reset_bandwidth":
            ok = reset_bandwidth_limit(root_service)
        elif action == "scale_resources":
            ok = scale_resources(
                root_service,
                cpu_limit=policy["default_cpu"],
                memory_limit=policy["default_memory"],
            )
        else:
            log_healing_action("pre_restart", root_service, "skipped", f"unknown_action={action}")
            ok = False

        if ok:
            any_success = True

    return any_success


def cascade_restart(root_service):
    """
    Restart a service and all its dependents in dependency order.
    E.g., if database is root -> restart database, then payment, then gateway.
    """
    dependency_order = get_dependency_order()

    if root_service not in dependency_order:
        print(f"  {root_service} not in dependency order")
        return restart_service(root_service)

    root_idx = dependency_order.index(root_service)
    restart_chain = dependency_order[root_idx:]
    print(f"\n  Cascade restart chain: {restart_chain}")

    all_success = True
    for svc in restart_chain:
        success = restart_service(svc)
        if not success:
            all_success = False
        time.sleep(2)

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

        if health["latency"] is not None and health["latency"] > latency_thresh:
            print(f"  {service}: FAILING (latency {health['latency']}s > {latency_thresh}s)")
            failing.append(service)
            continue

        if not health["healthy"]:
            print(f"  {service}: FAILING (unhealthy endpoint)")
            failing.append(service)
            continue

        is_failing, prob = predict_service_failure(service)
        if is_failing:
            print(f"  {service}: FAILING (prob={prob:.4f} > {failure_prob_thresh})")
            failing.append(service)
            continue

        print(f"  {service}: healthy (latency={health['latency']}s, lstm_prob={prob:.4f})")

    return failing


def healing_cycle():
    """Run a complete healing cycle with retries."""
    print(f"\n  Config: cooldown={COOLDOWN}s, max_retries={MAX_RETRIES}")

    for attempt in range(1, MAX_RETRIES + 1):
        print(f"\n{'=' * 40}")
        print(f"  Healing Attempt {attempt}/{MAX_RETRIES}")
        print(f"{'=' * 40}")

        failing_services = get_failing_services()

        if not failing_services:
            print("\n  System Healthy. No healing required.")
            log_healing_action("check", "all", "healthy")
            return

        root = find_root_cause(failing_services)

        if root:
            print(f"\n  Root Cause: {root}")
            log_healing_action("rca", root, "identified", f"failing: {failing_services}")

            first_action_done = try_pre_restart_actions(root)
            if first_action_done:
                print(f"\n  Cooldown for {COOLDOWN}s after first-line action...")
                time.sleep(COOLDOWN)
                print("\n  Rechecking after first-line action...")
                post_first = get_failing_services()
                if not post_first:
                    print("\n  System stabilized after first-line RCA action.")
                    log_healing_action("heal", root, "stabilized_pre_restart")
                    return
                log_healing_action("heal", root, "pre_restart_partial", f"remaining: {post_first}")

            cascade_restart(root)

            print(f"\n  Cooldown for {COOLDOWN}s...")
            time.sleep(COOLDOWN)

            print("\n  Rechecking system state...")
            new_failures = get_failing_services()

            if not new_failures:
                print("\n  System stabilized after healing.")
                log_healing_action("heal", root, "stabilized")
                return
            print(f"\n  Failures persist: {new_failures}")
            log_healing_action("heal", root, "partial", f"remaining: {new_failures}")
        else:
            print("\n  No root cause identified.")
            log_healing_action("rca", "unknown", "no_root_cause")
            break

    print(f"\n  Max retries ({MAX_RETRIES}) exhausted. Manual intervention needed.")
    log_healing_action("heal", "system", "exhausted", f"after {MAX_RETRIES} attempts")


if __name__ == "__main__":
    healing_cycle()
