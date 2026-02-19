"""
LSTM Per-Service Trainer — Dynamic Version
Reads ML hyperparameters from config.yaml, auto-discovers service datasets.
"""

import os
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from sklearn.model_selection import train_test_split
from config_loader import get_ml_config, get_path

ml = get_ml_config()
DATA_DIR = get_path("lstm_datasets_dir") or "lstm_datasets"
MODEL_DIR = get_path("models_dir") or "models"
HIDDEN_SIZE = ml.get("hidden_size", 8)
EPOCHS = ml.get("epochs", 200)
LEARNING_RATE = ml.get("learning_rate", 0.005)
TEST_SPLIT = ml.get("test_split", 0.2)

os.makedirs(MODEL_DIR, exist_ok=True)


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


def train_model(file_path):
    """Train an LSTM model for a single service."""
    service_name = os.path.basename(file_path).replace("lstm_", "").replace(".csv", "")
    print(f"\n--- Training: {service_name} ---")

    df = pd.read_csv(file_path)

    X = df.iloc[:, :-1].values
    y = df["label"].values

    if len(set(y)) < 2:
        print(f"  ⚠ Not enough class variation. Skipping.")
        return

    # Stratified split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=TEST_SPLIT, random_state=42, stratify=y
    )

    X_train = torch.tensor(X_train, dtype=torch.float32).unsqueeze(-1)
    X_test = torch.tensor(X_test, dtype=torch.float32).unsqueeze(-1)
    y_train = torch.tensor(y_train, dtype=torch.float32)
    y_test = torch.tensor(y_test, dtype=torch.float32)

    model = LSTMModel()
    criterion = nn.BCEWithLogitsLoss()
    optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE)

    print(f"  Config: hidden={HIDDEN_SIZE}, lr={LEARNING_RATE}, epochs={EPOCHS}")

    for epoch in range(EPOCHS):
        model.train()
        outputs = model(X_train)
        loss = criterion(outputs.squeeze(), y_train)

        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

        if (epoch + 1) % 50 == 0:
            print(f"  Epoch {epoch+1}/{EPOCHS}, Loss: {loss.item():.4f}")

    model.eval()
    with torch.no_grad():
        logits = model(X_test)
        probs = torch.sigmoid(logits).squeeze()
        predictions = (probs > 0.5).float()
        accuracy = (predictions == y_test).sum().item() / len(y_test)

    print(f"  ✅ {service_name} Accuracy: {accuracy:.4f}")

    model_path = os.path.join(MODEL_DIR, f"lstm_{service_name}.pth")
    torch.save(model.state_dict(), model_path)
    print(f"  Saved: {model_path}")


def main():
    """Auto-discover and train models for all available service datasets."""
    print("=== LSTM Trainer (Dynamic) ===")
    print(f"  Data dir: {DATA_DIR}")
    print(f"  Model dir: {MODEL_DIR}")

    datasets = [f for f in os.listdir(DATA_DIR) if f.endswith(".csv")]

    if not datasets:
        print("  No datasets found!")
        return

    print(f"  Found {len(datasets)} datasets: {datasets}")

    for file in datasets:
        train_model(os.path.join(DATA_DIR, file))

    print("\n=== Training Complete ===")


if __name__ == "__main__":
    main()
