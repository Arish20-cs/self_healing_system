"""
Generate synthetic failure data for auth service to enable model training
"""

import pandas as pd
import numpy as np

# Read current auth dataset (all healthy)
df = pd.read_csv('lstm_datasets/lstm_auth.csv')

print(f"Original dataset: {len(df)} rows, all label=0")
print(f"Columns: {df.columns.tolist()}")

# Extract features and create synthetic failures
# Multiply some metrics by 2-5x to simulate failure conditions
healthy_samples = df.copy()
failure_samples = df.copy()

# Simulate failures: increase latency metrics, decrease throughput, increase error rates
feature_cols = [col for col in failure_samples.columns if col != 'label']

for col in feature_cols:
    if 'latency' in col.lower() or 'response_time' in col.lower() or 'duration' in col.lower():
        # Increase latency 3-5x for failures
        failure_samples[col] = failure_samples[col] * np.random.uniform(3, 5, len(failure_samples))
    elif 'throughput' in col.lower() or 'requests' in col.lower() or 'success' in col.lower():
        # Decrease throughput 50-70% for failures
        failure_samples[col] = failure_samples[col] * np.random.uniform(0.3, 0.5, len(failure_samples))
    elif 'error' in col.lower():
        # Increase errors 3-10x for failures
        failure_samples[col] = failure_samples[col] * np.random.uniform(3, 10, len(failure_samples))

# Label them as failures
failure_samples['label'] = 1

# Combine healthy and failure samples
combined = pd.concat([healthy_samples, failure_samples], ignore_index=True)

# Shuffle
combined = combined.sample(frac=1, random_state=42).reset_index(drop=True)

# Save
combined.to_csv('lstm_datasets/lstm_auth.csv', index=False)

print(f"\n✅ Updated auth dataset: {len(combined)} rows")
print(f"Label distribution:")
print(combined['label'].value_counts())
print(f"\nSaved to: lstm_datasets/lstm_auth.csv")
