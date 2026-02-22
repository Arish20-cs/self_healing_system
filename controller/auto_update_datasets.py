"""
Auto-update LSTM datasets from collected logs
Run this periodically to refresh datasets after injections
"""

import os
import subprocess
import sys

os.chdir('controller')
sys.path.insert(0, '.')

print("=" * 70)
print("AUTO-UPDATING LSTM DATASETS")
print("=" * 70)

# Step 1: Collect telemetry from logs
print("\n[1/3] Collecting telemetry from logs...")
print("-" * 70)
exec(open('telemetry_collector.py').read())

# Step 2: Build LSTM datasets
print("\n\n[2/3] Building LSTM datasets...")
print("-" * 70)
exec(open('dataset_builder.py').read())

# Step 3: Retrain models
print("\n\n[3/3] Retraining models with updated data...")
print("-" * 70)
exec(open('train_lstm_per_service.py').read())

print("\n" + "=" * 70)
print("✅ LSTM DATASETS UPDATED & MODELS RETRAINED")
print("=" * 70)
