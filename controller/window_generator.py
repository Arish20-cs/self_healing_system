"""
Window Generator — Dynamic Version
Generates LSTM training windows for all services from config.
"""

import os
import pandas as pd
from config_loader import get_services, get_ml_config, get_path

INPUT_FILE = get_path("ml_dataset") or "ml_dataset.csv"
OUTPUT_DIR = get_path("lstm_datasets_dir") or "lstm_datasets"

ml_config = get_ml_config()
WINDOW_SIZE = ml_config.get("window_size", 8)

os.makedirs(OUTPUT_DIR, exist_ok=True)


def generate_windows(service_name):
    """Generate sliding-window sequences for a service's latency data."""
    df = pd.read_csv(INPUT_FILE)

    df = df[df["service"] == service_name]
    df = df.sort_values("timestamp")

    if len(df) < WINDOW_SIZE + 1:
        print(f"  {service_name}: Not enough data ({len(df)} rows, need {WINDOW_SIZE + 1}). Skipping.")
        return

    latencies = df["latency"].values
    labels = df["failure"].values

    windows = []
    window_labels = []

    for i in range(len(latencies) - WINDOW_SIZE):
        window = latencies[i:i + WINDOW_SIZE]
        label = labels[i + WINDOW_SIZE - 1]
        windows.append(window)
        window_labels.append(label)

    window_df = pd.DataFrame(windows)
    window_df["label"] = window_labels

    output_path = os.path.join(OUTPUT_DIR, f"lstm_{service_name}.csv")
    window_df.to_csv(output_path, index=False)

    print(f"  {service_name}: {len(window_df)} windows (window_size={WINDOW_SIZE})")


def main():
    """Generate windows for all configured services."""
    services = get_services()

    print(f"=== Window Generator ===")
    print(f"  Window size: {WINDOW_SIZE} (from config)")
    print(f"  Services: {services}\n")

    for service in services:
        generate_windows(service)


if __name__ == "__main__":
    main()
