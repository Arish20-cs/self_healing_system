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
from healing_engine import healing_cycle, log_healing_action, get_failing_services
from config_loader import get_services, get_threshold, get_thresholds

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

    # Use the same failure detection logic as healing engine
    failing_services = get_failing_services()

    # If failures found, trigger healing
    if failing_services:
        print(f"\n  🚨 Failing services detected: {failing_services}")
        print(f"  🔧 Triggering healing cycle...\n")
        log_healing_action("auto_detect", str(failing_services), "failing")
        healing_cycle()
    else:
        print(f"\n  ✅ All services healthy. No action needed.")

    return len(failing_services)


def run_auto_healer(interval=15):
    """Run the continuous auto-healing loop."""
    print_banner()
    thresholds = get_thresholds()
    print(f"  Config:")
    print(f"    Services:            {get_services()}")
    print(f"    Check interval:      {interval}s")
    print(f"    Latency threshold:   {thresholds.get('latency', 2.0)}s")
    print(f"    Probability thresh:  {thresholds.get('failure_probability', 0.7)}")
    print(f"    Cooldown:            {get_threshold('cooldown_seconds')}s")
    print(f"    Max retries:         {get_threshold('max_retries')}")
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
