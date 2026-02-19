"""
Dataset Builder — Dynamic Version
Reads thresholds from config.yaml instead of hardcoded values.
"""

import pandas as pd
from config_loader import get_threshold, get_path

INPUT_FILE = get_path("telemetry_output") or "telemetry_dataset.csv"
OUTPUT_FILE = get_path("ml_dataset") or "ml_dataset.csv"
LATENCY_THRESHOLD = get_threshold("latency") or 2.0


def create_failure_label(row):
    """Label a telemetry row as failure (1) or healthy (0)."""
    try:
        latency = float(row["latency"]) if row["latency"] else 0
        status = row["status"]

        # Condition 1: High latency (threshold from config)
        if latency > LATENCY_THRESHOLD:
            return 1

        # Condition 2: Non-200 status code
        if pd.notna(status):
            try:
                status_int = int(status)
                if status_int != 200:
                    return 1
            except (ValueError, TypeError):
                pass

        return 0

    except Exception:
        return 1


def build_dataset():
    """Build the ML-ready dataset with failure labels."""
    df = pd.read_csv(INPUT_FILE)

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.sort_values("timestamp")
    df["latency"] = pd.to_numeric(df["latency"], errors="coerce").fillna(0)
    df["failure"] = df.apply(create_failure_label, axis=1)

    df.to_csv(OUTPUT_FILE, index=False)

    services = df["service"].unique()

    print(f"=== ML Dataset Built ===")
    print(f"  Latency threshold: {LATENCY_THRESHOLD}s (from config)")
    print(f"  Total samples: {len(df)}")
    print(f"  Failure samples: {df['failure'].sum()}")
    print(f"  Services: {list(services)}")

    # Per-service breakdown
    for svc in services:
        svc_df = df[df["service"] == svc]
        fails = svc_df["failure"].sum()
        pct = (fails / len(svc_df) * 100) if len(svc_df) > 0 else 0
        print(f"    {svc}: {len(svc_df)} samples, {fails} failures ({pct:.1f}%)")


if __name__ == "__main__":
    build_dataset()
