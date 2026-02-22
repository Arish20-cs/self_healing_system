"""
RCA Engine — Dynamic Version
Uses config-driven dependency order and thresholds for root cause analysis.
"""

import os
import torch
import pandas as pd
import torch.nn as nn
from config_loader import (
    get_services,
    get_dependency_order,
    get_threshold,
    get_ml_config,
    get_path,
)

MODEL_DIR = get_path("models_dir") or "models"
DATA_DIR = get_path("lstm_datasets_dir") or "lstm_datasets"
FAILURE_THRESHOLD = get_threshold("failure_probability") or 0.7
DEPENDENCY_ORDER = get_dependency_order()

ml = get_ml_config()
HIDDEN_SIZE = ml.get("hidden_size", 8)


class LSTMModel(nn.Module):
    def __init__(self, input_size=1, hidden_size=HIDDEN_SIZE):
        super(LSTMModel, self).__init__()
        self.lstm = nn.LSTM(input_size, hidden_size, batch_first=True)
        self.fc = nn.Linear(hidden_size, 1)

    def forward(self, x):
        out, _ = self.lstm(x)
        out = out[:, -1, :]
        out = self.fc(out)
        return out  # raw logits


def load_model(service_name):
    """Load a trained LSTM model for a service."""
    model_path = os.path.join(MODEL_DIR, f"lstm_{service_name}.pth")

    if not os.path.exists(model_path):
        print(f"  ⚠ Model not found: {model_path}")
        return None

    model = LSTMModel()
    model.load_state_dict(torch.load(model_path, weights_only=True))
    model.eval()
    return model


def predict_service_failure(service_name):
    """Predict failure probability for a service using its LSTM model.
    Returns: (is_failing: bool, probability: float)
    """
    dataset_path = os.path.join(DATA_DIR, f"lstm_{service_name}.csv")

    if not os.path.exists(dataset_path):
        print(f"  ⚠ Dataset not found: {dataset_path}")
        return False, 0.0

    df = pd.read_csv(dataset_path)

    if len(df) == 0:
        return False, 0.0

    # Get latest window
    latest_window = df.iloc[-1, :-1].values.reshape(1, -1)
    X = torch.tensor(latest_window, dtype=torch.float32).unsqueeze(-1)

    model = load_model(service_name)
    if model is None:
        return False, 0.0

    with torch.no_grad():
        logits = model(X)
        prob = torch.sigmoid(logits).squeeze().item()
        print(f"  {service_name}: probability={prob:.4f} (threshold={FAILURE_THRESHOLD})")

        return prob > FAILURE_THRESHOLD, prob


def find_root_cause(failing_services):
    """
    Identify root cause using config-driven dependency order.
    The deepest dependency that is failing is most likely the root cause.
    """
    for service in DEPENDENCY_ORDER:
        if service in failing_services:
            return service
    return None


def run_rca():
    """Run full Root Cause Analysis across all services."""
    services = get_services()
    failing_services = []

    print("\n=== Root Cause Analysis ===")
    print(f"  Dependency order: {DEPENDENCY_ORDER}")
    print(f"  Failure threshold: {FAILURE_THRESHOLD}")
    print(f"\n--- Predictions ---")

    for service in services:
        is_failing, prob = predict_service_failure(service)

        if is_failing:
            failing_services.append(service)

    if not failing_services:
        print("\n✅ System Healthy — no predicted failures.")
        return None

    root = find_root_cause(failing_services)

    print(f"\n❌ Failing Services: {failing_services}")
    print(f"🔍 Root Cause: {root}")

    return root


if __name__ == "__main__":
    run_rca()
