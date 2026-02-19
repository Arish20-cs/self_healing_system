# 🛡️ Self-Healing Microservice System

> **An AI-powered, config-driven microservice platform that automatically detects failures, performs root cause analysis, and self-heals — with a real-time command center dashboard.**

---

## ✨ Key Features

| Feature | Description |
|---------|-------------|
| 🧠 **LSTM Failure Prediction** | Per-service neural networks predict failures before they happen |
| 🔄 **Auto-Healing** | Automatic cascade restart with dependency-aware ordering |
| 📡 **Live Dashboard** | Real-time command center with interactive controls |
| ⚙️ **Config-Driven** | Add/remove services by editing one YAML file — zero code changes |
| 🔍 **Root Cause Analysis** | Identifies the true source of cascading failures |
| 💉 **Fault Injection** | Inject latency, crashes from the dashboard for testing |
| 📊 **Telemetry Pipeline** | Automated log collection → dataset → ML training pipeline |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    COMMAND CENTER (Dashboard)                     │
│        http://localhost:9000 — Real-time Monitoring & Control    │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│   ┌──────────────────── CONTROLLER LAYER ────────────────────┐   │
│   │                                                           │   │
│   │  config.yaml ──→ config_loader.py ──→ All Components     │   │
│   │                                                           │   │
│   │  telemetry_collector.py  →  dataset_builder.py            │   │
│   │          ↓                        ↓                       │   │
│   │  window_generator.py  →  train_lstm_per_service.py        │   │
│   │          ↓                        ↓                       │   │
│   │  rca_engine.py (Root Cause) → healing_engine.py (Healer) │   │
│   │          ↓                        ↓                       │   │
│   │  service_registry.py ←── Docker API + Health Checks       │   │
│   │                                                           │   │
│   └───────────────────────────────────────────────────────────┘   │
│                                                                   │
│   ┌──────────────────── SERVICE LAYER ───────────────────────┐   │
│   │                                                           │   │
│   │  ┌─────────┐    ┌──────┐    ┌─────────┐    ┌──────────┐ │   │
│   │  │ Gateway  │───→│ Auth │    │ Payment │───→│ Database │ │   │
│   │  │ :8000   │    │:8001 │    │ :8002   │    │ :8003    │ │   │
│   │  └─────────┘    └──────┘    └─────────┘    └──────────┘ │   │
│   │       │              │           │               │       │   │
│   │       └──────────────┴───────────┴───────────────┘       │   │
│   │                    Docker Network                         │   │
│   └───────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 📂 Project Structure

```
self_healing_system/
├── config.yaml                    # ⭐ Central configuration (single source of truth)
├── docker-compose.yml             # Container orchestration with healthchecks
│
├── services/                      # Microservices
│   ├── gateway/                   # API Gateway (port 8000)
│   │   ├── app.py                 #   Routes: / /health /status /inject
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── auth/                      # Auth Service (port 8001)
│   │   ├── app.py                 #   Routes: / /health /status /inject
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── payment/                   # Payment Service (port 8002)
│   │   ├── app.py                 #   Routes: / /health /status /inject
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   └── database/                  # Database Service (port 8003)
│       ├── app.py                 #   Routes: / /health /status /inject
│       ├── Dockerfile
│       └── requirements.txt
│
├── controller/                    # AI & Healing Engine
│   ├── config_loader.py           # Dynamic config reader + topological sort
│   ├── service_registry.py        # Live Docker discovery + health checks
│   ├── telemetry_collector.py     # Log collection → CSV/JSON
│   ├── dataset_builder.py         # Feature engineering for ML
│   ├── window_generator.py        # Sliding window sequences
│   ├── train_lstm_per_service.py  # Per-service LSTM training
│   ├── rca_engine.py              # Root Cause Analysis
│   ├── healing_engine.py          # Cascade restart + audit logging
│   ├── auto_healer.py             # Continuous monitoring loop
│   ├── dashboard.py               # Flask web dashboard backend
│   ├── requirements.txt
│   └── templates/
│       └── dashboard.html         # Interactive dashboard frontend
│
└── logs/                          # Service log volumes
    ├── gateway/
    ├── auth/
    ├── payment/
    └── database/
```

---

## 🚀 Quick Start

### Prerequisites

- **Docker Desktop** — running and accessible
- **Python 3.10+** — for the controller and dashboard

### 1. Clone & Install

```bash
cd self_healing_system

# Install controller dependencies
cd controller
pip install -r requirements.txt
cd ..
```

### 2. Start the Services

```bash
docker-compose up --build -d
```

This starts 4 services with:
- ✅ Health checks on every container
- 🔄 Automatic restart policies
- 🌐 Shared Docker network (`healing-net`)
- 📊 Log volumes mounted for telemetry

### 3. Launch the Dashboard

```bash
cd controller
python dashboard.py
```

Open **http://localhost:9000** — you'll see the full Command Center.

### 4. Verify Everything Works

```bash
# Check all services are healthy
docker ps

# Test the gateway
curl http://localhost:8000

# Check health endpoints
curl http://localhost:8000/health
curl http://localhost:8001/health
curl http://localhost:8002/health
curl http://localhost:8003/health
```

---

## 🎮 Dashboard — Command Center

The dashboard at **http://localhost:9000** provides full control:

### 🔧 Control Panel
| Button | Action |
|--------|--------|
| ⚡ Run Healing Cycle | One-shot RCA + cascade restart |
| ▶ Start Auto-Healer | Continuous monitoring (configurable interval) |
| ■ Stop Auto-Healer | Stop automatic monitoring |

### ⚡ Service Cards (per service)
| Button | Action |
|--------|--------|
| 💉 Latency | Inject 4s latency into the service |
| 💥 Crash | Crash the service container |
| ✅ Normal | Remove all fault injection |
| 🔄 Restart | Restart the container |

### 🧠 LSTM Predictions Panel
- **Animated ring gauges** with real-time failure probability
- **Sparkline charts** showing 30-point probability history
- **Risk badges**: ✅ STABLE → ⚡ WARNING → ⚠️ CRITICAL
- **4-factor analysis**: latency + health + failure streak + dependency health

---

## 💉 Testing Self-Healing

### From the Dashboard (Recommended)

1. Open **http://localhost:9000**
2. Click **💉 Latency** on the **database** card
3. Watch the prediction gauge spike from green → amber/red
4. Click **⚡ Run Healing Cycle** or start the **Auto-Healer**
5. Watch the system detect and heal the failure
6. Check the **Healing Action Log** at the bottom

### From the Terminal

```bash
# Inject latency into database
curl "http://localhost:8003/inject?type=latency"

# Run the auto-healer (continuous)
cd controller
python auto_healer.py --interval 10

# Or run a single healing cycle
python healing_engine.py

# Reset the database to normal
curl "http://localhost:8003/inject?type=normal"
```

### Injection Modes

| Mode | Effect |
|------|--------|
| `latency` | Adds 4-second delay to all requests |
| `crash` | Terminates the process (Docker restarts it) |
| `normal` | Removes all fault injection |

---

## ⚙️ Configuration

All system behavior is controlled by **`config.yaml`** — the single source of truth.

```yaml
services:
  gateway:
    port: 5000
    external_port: 8000
    dependencies: [auth, payment]
    env:
      AUTH_URL: "http://auth:5000"
      PAYMENT_URL: "http://payment:5000"

  auth:
    port: 5000
    external_port: 8001
    dependencies: []

  payment:
    port: 5000
    external_port: 8002
    dependencies: [database]
    env:
      DATABASE_URL: "http://database:5000"

  database:
    port: 5000
    external_port: 8003
    dependencies: []

thresholds:
  latency: 2.0              # Seconds — above this = anomaly
  failure_probability: 0.7   # LSTM threshold for "failure predicted"
  cooldown_seconds: 10       # Wait between restart attempts
  max_retries: 3             # Max restart attempts per service

ml:
  window_size: 8             # LSTM sliding window
  hidden_size: 8             # LSTM hidden layer size
  epochs: 200                # Training epochs
  learning_rate: 0.005
  test_split: 0.2

dashboard:
  host: "0.0.0.0"
  port: 9000
```

### Adding a New Service

1. Add entry to `config.yaml` under `services:`
2. Create `services/<name>/` with `app.py`, `Dockerfile`, `requirements.txt`
3. Add the service to `docker-compose.yml`
4. Run `docker-compose up --build -d`
5. **Done** — all controller scripts automatically pick it up

---

## 🧠 ML Pipeline

The system includes a complete machine learning pipeline:

```
Service Logs → Telemetry Collector → Dataset Builder → Window Generator → LSTM Training
                                                                              ↓
                              Dashboard ← Healing Engine ← RCA Engine ← Predictions
```

### Run the Full Pipeline

```bash
cd controller

# Step 1: Collect telemetry from service logs
python telemetry_collector.py

# Step 2: Build ML dataset with failure labels
python dataset_builder.py

# Step 3: Generate sliding-window sequences
python window_generator.py

# Step 4: Train per-service LSTM models
python train_lstm_per_service.py

# Step 5: Run root cause analysis
python rca_engine.py

# Step 6: Execute healing based on predictions
python healing_engine.py
```

---

## 🔗 Dependency Management

The system uses **topological sorting** to determine safe restart order:

```
Dependency Graph:                    Restart Order:
                                     
  gateway → auth                     1. auth     (no deps)
  gateway → payment → database       2. database (no deps)
                                     3. payment  (needs database)
                                     4. gateway  (needs auth + payment)
```

When database fails, the healer restarts in order: `database → payment → gateway`

---

## 📡 API Reference

### Service Endpoints (all services)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Main service functionality |
| `/health` | GET | Health check → `{"status": "healthy"}` |
| `/status` | GET | Service metadata (name, mode, upstreams) |
| `/inject?type=MODE` | GET | Inject failure: `latency`, `crash`, `normal` |

### Dashboard API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/status` | GET | Live health of all services |
| `/api/config` | GET | Current system configuration |
| `/api/predictions` | GET | Live failure predictions + history |
| `/api/healing-log` | GET | Recent healing actions |
| `/api/telemetry-summary` | GET | Per-service telemetry stats |
| `/api/inject` | POST | `{"service":"...", "mode":"..."}` |
| `/api/heal` | POST | Trigger manual healing cycle |
| `/api/restart` | POST | `{"service":"..."}` restart specific |
| `/api/auto-healer/start` | POST | `{"interval": 15}` start auto-healer |
| `/api/auto-healer/stop` | POST | Stop auto-healer |
| `/api/auto-healer/status` | GET | Auto-healer state + log |

---

## 🛠️ Technology Stack

| Layer | Technology |
|-------|-----------|
| Services | Python, Flask |
| Containers | Docker, Docker Compose |
| ML | PyTorch (LSTM), scikit-learn, pandas |
| Dashboard | Flask, HTML/CSS/JS, SVG Charts |
| Config | YAML |
| Service Discovery | Docker API, HTTP Health Checks |
| Logging | Structured JSON logging |

---

## 📋 Healing Workflow

```
1. DETECT    →  Health check finds unhealthy service
2. ANALYZE   →  LSTM predicts failure probability
3. RCA       →  Root Cause Analysis traces dependency chain
4. PLAN      →  Topological sort determines restart order
5. HEAL      →  Cascade restart: deepest dependency first
6. VERIFY    →  Re-check health after cooldown
7. AUDIT     →  Log all actions to healing_actions.log
```

---

## 📁 Key Files Explained

| File | Purpose |
|------|---------|
| `config.yaml` | Single source of truth for all system configuration |
| `config_loader.py` | Reads config, provides typed access, topological sort |
| `service_registry.py` | Docker API discovery + HTTP health checking |
| `telemetry_collector.py` | Collects and parses service logs into datasets |
| `dataset_builder.py` | Adds failure labels based on latency thresholds |
| `window_generator.py` | Creates sliding-window sequences for LSTM |
| `train_lstm_per_service.py` | Trains individual LSTM model per service |
| `rca_engine.py` | Loads models, predicts failures, finds root cause |
| `healing_engine.py` | Restarts services in dependency order with retries |
| `auto_healer.py` | Continuous monitoring + auto-healing loop |
| `dashboard.py` | Web dashboard backend with control APIs |
| `dashboard.html` | Interactive frontend with gauges and sparklines |

---

## ⚠️ Troubleshooting

| Issue | Fix |
|-------|-----|
| Services not starting | Run `docker-compose up --build` |
| Dashboard can't reach services | Ensure Docker is running and containers are healthy |
| "Module not found" errors | Run `pip install -r controller/requirements.txt` |
| Health checks failing | Check if `curl` is installed in containers (Dockerfiles include it) |
| Predictions show "No Data" | Let the dashboard run for ~15 seconds to collect history |

---

## 📄 License

This project is for educational and demonstration purposes.

---

<p align="center">
  <b>Built with 🛡️ Self-Healing Architecture</b><br>
  <i>Dynamic • Intelligent • Resilient</i>
</p>
