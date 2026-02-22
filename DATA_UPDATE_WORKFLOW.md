# Data Update Workflow

When you **inject latency/crash** via the dashboard, the change happens in **3 stages**:

## Stage 1: Injection Happens (Automatic)
```
Click "Inject Latency" button on dashboard
    ↓
Service sets failure mode + generates load
    ↓
Requests are logged to: logs/database/database.log
```

## Stage 2: Collect Telemetry (Manual)
```bash
cd controller
python telemetry_collector.py
```
**Output:** `telemetry_dataset.csv`
- Parses raw logs from all services
- Extracts: timestamp, service, trace_id, latency, status

## Stage 3: Build LSTM Datasets (Manual)
```bash
python dataset_builder.py
```
**Output:** `lstm_database.csv`, `lstm_gateway.csv`, etc.
- Reads telemetry
- Applies **latency threshold (2.0s)** from config
- Labels rows as failures (label=1) or healthy (label=0)

## Stage 4: Retrain Models (Manual/Auto)
```bash
python train_lstm_per_service.py
```
**Output:** `models/lstm_*.pth`
- Uses updated LSTM datasets
- Trains new models that understand the failure patterns

---

## Quick Process After Each Injection Test

```bash
# All in one step:
python auto_update_datasets.py
```

This runs all 3 steps automatically!

---

## Why Multiple Steps?

| Component | Updates When | Reason |
|-----------|---|---|
| **Service Logs** | Immediately | Services log each request |
| **Telemetry CSV** | You run collector | Parse structured format from logs |
| **LSTM Datasets** | You run builder | Extract features, apply labels |
| **Models** | You run trainer | Learn from updated data |

---

## Example: Testing Latency Injection

1. **Click Dashboard:** "Inject Latency" on database
2. **Check Logs:** `logs/database/database.log` has 4.0s latency entries
3. **Update Datasets:**
   ```bash
   python auto_update_datasets.py
   ```
4. **Check LSTM:** `lstm_datasets/lstm_database.csv` now has failure rows
5. **Run Auto-Healer:** System detects high probability → triggers healing

---

## Current Status of Your System

✅ **Database Dataset:** 352 rows, 216 failures (61.4%)
✅ **Gateway Dataset:** 351 rows, 222 failures (63.3%) 
✅ **Payment Dataset:** 351 rows, 215 failures (61.3%)
✅ **Auth Dataset:** 702 rows, 351 failures (50%)

**All LSTM Models Trained:** `models/lstm_*.pth` ✅

Next: Use `auto_update_datasets.py` after each injection to keep models fresh!
