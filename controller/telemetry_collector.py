"""
Telemetry Collector — Dynamic Version
Discovers service logs dynamically from config and parses structured trace data.
"""

import os
import csv
import json
from datetime import datetime
from config_loader import get_services, get_path

print("=== Dynamic Telemetry Collector ===")


def parse_log_line(line):
    """Parse a structured log line into a telemetry record."""
    try:
        if "trace=" not in line:
            return None

        parts = line.strip().split("|")
        if len(parts) < 3:
            return None

        timestamp = parts[0].strip()
        service_part = parts[1].strip()
        data_part = parts[2:]

        if "=" not in service_part:
            return None

        service = service_part.split("=")[1].strip()

        trace = None
        latency = None
        status = None

        for item in data_part:
            item = item.strip()
            if item.startswith("trace="):
                trace = item.split("=")[1]
            elif item.startswith("latency="):
                latency = item.split("=")[1]
            elif item.startswith("status="):
                status = item.split("=")[1]

        if trace is None:
            return None

        return [timestamp, service, trace, latency, status]

    except Exception:
        return None


def collect_logs():
    """Dynamically collect logs from all configured services."""
    log_base = get_path("log_base") or "../logs"
    output_file = get_path("telemetry_output") or "telemetry_dataset.csv"
    services = get_services()

    rows = []

    if not os.path.exists(log_base):
        print(f"Logs directory not found: {log_base}")
        return

    # Dynamically discover log folders
    discovered_folders = set(os.listdir(log_base))
    configured_services = set(services)

    # Warn about unconfigured log folders
    unknown = discovered_folders - configured_services
    if unknown:
        print(f"⚠ Found logs for unconfigured services: {unknown}")

    # Process all discovered folders (not just configured ones)
    for service_folder in discovered_folders:
        service_path = os.path.join(log_base, service_folder)

        if not os.path.isdir(service_path):
            continue

        file_count = 0
        for file in os.listdir(service_path):
            file_path = os.path.join(service_path, file)

            try:
                with open(file_path, "r") as f:
                    for line in f:
                        parsed = parse_log_line(line)
                        if parsed:
                            rows.append(parsed)
                            file_count += 1
            except Exception:
                continue

        print(f"  {service_folder}: {file_count} records")

    # Write CSV dataset
    with open(output_file, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["timestamp", "service", "trace", "latency", "status"])
        writer.writerows(rows)

    # Also write JSON for dashboard consumption
    json_output = output_file.replace(".csv", ".json")
    json_rows = [
        {"timestamp": r[0], "service": r[1], "trace": r[2], "latency": r[3], "status": r[4]}
        for r in rows
    ]
    with open(json_output, "w") as jf:
        json.dump(json_rows, jf, indent=2)

    print(f"\nTelemetry collected: {len(rows)} total records")
    print(f"  CSV: {output_file}")
    print(f"  JSON: {json_output}")


if __name__ == "__main__":
    collect_logs()
