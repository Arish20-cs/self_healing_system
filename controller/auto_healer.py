"""
Auto-Healer — Continuous Self-Healing Loop
Automatically monitors services and heals failures without manual intervention.

Usage:
    python auto_healer.py              # Run with default 15s interval
    python auto_healer.py --interval 10 # Custom check interval
"""

import time
import sys
import argparse
from datetime import datetime
from service_registry import ServiceRegistry
from healing_engine import healing_cycle, log_healing_action
from config_loader import get_services, get_threshold

registry = ServiceRegistry()


def print_banner():
    print("""
╔══════════════════════════════════════════════════╗
║       🛡️  SELF-HEALING AUTO-MONITOR  🛡️          ║
║       Continuous Health Check & Auto-Heal        ║
╚══════════════════════════════════════════════════╝
    """)


def check_and_heal(cycle_num):
    """Run one check-and-heal cycle."""
    now = datetime.now().strftime("%H:%M:%S")
    print(f"\n{'─'*50}")
    print(f"  Cycle #{cycle_num} @ {now}")
    print(f"{'─'*50}")

    # Step 1: Quick health check via HTTP
    services = get_services()
    unhealthy = []

    print("\n  📡 Health Checks:")
    for svc in services:
        health = registry.check_health(svc)
        if health["healthy"]:
            print(f"    ✅ {svc}: healthy ({health['latency']}s)")
        else:
            print(f"    ❌ {svc}: UNHEALTHY ({health['response']})")
            unhealthy.append(svc)

    # Step 2: If unhealthy services found, trigger healing
    if unhealthy:
        print(f"\n  🚨 Unhealthy services detected: {unhealthy}")
        print(f"  🔧 Triggering healing cycle...\n")
        log_healing_action("auto_detect", str(unhealthy), "unhealthy")
        healing_cycle()
    else:
        print(f"\n  ✅ All {len(services)} services healthy. No action needed.")

    return len(unhealthy)


def run_auto_healer(interval=15):
    """Run the continuous auto-healing loop."""
    print_banner()
    print(f"  Config:")
    print(f"    Services:       {get_services()}")
    print(f"    Check interval: {interval}s")
    print(f"    Cooldown:       {get_threshold('cooldown_seconds')}s")
    print(f"    Max retries:    {get_threshold('max_retries')}")
    print(f"\n  Press Ctrl+C to stop.\n")

    cycle = 0
    total_heals = 0

    try:
        while True:
            cycle += 1
            issues = check_and_heal(cycle)
            total_heals += 1 if issues > 0 else 0

            print(f"\n  ⏳ Next check in {interval}s... (healed {total_heals} times so far)")
            time.sleep(interval)

    except KeyboardInterrupt:
        print(f"\n\n  🛑 Auto-healer stopped after {cycle} cycles ({total_heals} heals).")
        print(f"  Check healing_actions.log for full audit trail.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Self-Healing Auto-Monitor")
    parser.add_argument("--interval", type=int, default=15, help="Seconds between health checks (default: 15)")
    args = parser.parse_args()

    run_auto_healer(interval=args.interval)
