# 📖 Self-Healing System — Technical Documentation

> Deep technical reference for the AI-powered self-healing microservice platform.

---

## Table of Contents

- [System Overview](#-system-overview)
- [Architecture Deep Dive](#-architecture-deep-dive)
- [Service Layer](#-service-layer)
- [Controller Layer](#-controller-layer)
- [ML Pipeline](#-ml-pipeline)
- [Dashboard & APIs](#-dashboard--apis)
- [Self-Healing Workflow](#-self-healing-workflow)
- [Configuration Reference](#-configuration-reference)
- [Deployment Guide](#-deployment-guide)
- [Development Guide](#-development-guide)

---

## 🔭 System Overview

The Self-Healing System is a demonstration of an **AI-driven infrastructure platform** where microservices automatically detect, diagnose, and recover from failures without human intervention.

### Design Principles

1. **Config-Driven** — All behavior flows from `config.yaml`; adding a service requires zero code changes
2. **Dependency-Aware** — Restarts respect the topological order so upstream services come back before downstream
3. **Observable** — Every action is logged, visualized, and available via API
4. **Predictive** — LSTM neural networks predict failures before they cascade
5. **Graceful Degradation** — Works without ML models (uses live health data), improves with them

---

## 🏗️ Architecture Deep Dive

### High-Level Data Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                         DATA FLOW DIAGRAM                          │
│                                                                     │
│  Services ────────→ Log Files ────→ Telemetry Collector             │
│  (runtime)          (volumes)       (parses structured logs)        │
│                                            │                        │
│                                            ▼                        │
│                                     telemetry_dataset.csv           │
│                                            │                        │
│                                            ▼                        │
│                                     Dataset Builder                 │
│                                 (adds failure labels)               │
│                                            │                        │
│                                            ▼                        │
│                                     ml_dataset.csv                  │
│                                            │                        │
│                                            ▼                        │
│                                     Window Generator                │
│                                 (sliding sequences)                 │
│                                            │                        │
│                                            ▼                        │
│                                 lstm_datasets/lstm_*.csv            │
│                                            │                        │
│                                            ▼                        │
│                                     LSTM Trainer                    │
│                                  (per-service model)                │
│                                            │                        │
│                                            ▼                        │
│                                   models/lstm_*.pth                 │
│                                            │                        │
│                                            ▼                        │
│  RCA Engine ←─── predictions ←──── Inference Loop                   │
│       │                                                             │
│       ▼                                                             │
│  Healing Engine  ──→  Docker Restart  ──→  Verify Health            │
│       │                                                             │
│       ▼                                                             │
│  healing_actions.log  ──→  Dashboard (real-time display)            │
└─────────────────────────────────────────────────────────────────────┘
```

### Request Flow Through Services

```
Client Request
     │
     ▼
┌─────────┐       ┌──────┐
│ Gateway  │──────→│ Auth │          (authenticates request)
│ :8000    │       │:8001 │
│          │       └──────┘
│          │
│          │       ┌─────────┐       ┌──────────┐
│          │──────→│ Payment │──────→│ Database │  (processes payment)
│          │       │ :8002   │       │ :8003    │
└─────────┘       └─────────┘       └──────────┘

Each service logs:  trace_id | service | latency | status
```

---

## 📦 Service Layer

Each service is a lightweight Flask application running inside a Docker container. All services share a common design pattern.

### Common Endpoints

Every service exposes exactly 4 routes:

| Route | Method | Purpose |
|-------|--------|---------|
| `/` | GET | Core business logic |
| `/health` | GET | Container health check (used by Docker + registry) |
| `/status` | GET | Human-readable status with metadata |
| `/inject?type=MODE` | GET | Fault injection for testing |

### Fault Injection System

Each service maintains a `FAILURE_MODE` variable that affects the root route:

```python
FAILURE_MODE = "normal"  # Options: "normal", "latency", "crash"

@app.route('/inject')
def inject():
    global FAILURE_MODE
    FAILURE_MODE = request.args.get('type', 'normal')
    return jsonify({"service": SERVICE_NAME, "mode": FAILURE_MODE})

@app.route('/')
def home():
    if FAILURE_MODE == "latency":
        time.sleep(4)                    # +4s delay
    elif FAILURE_MODE == "crash":
        os._exit(1)                      # Kill process (Docker restarts it)

    # ... normal business logic ...
```

### Service Details

#### 🌐 Gateway (port 8000 → internal 5000)
- **Role**: API entry point, request router
- **Dependencies**: `auth`, `payment`
- **Behavior**: Calls auth for authentication, payment for processing
- **Log Format**: `trace_id | gateway | latency | status_code`

#### 🔐 Auth (port 8001 → internal 5000)
- **Role**: Authentication service
- **Dependencies**: None (leaf node)
- **Behavior**: Simulates auth with random latency (5ms–100ms)
- **Log Format**: `trace_id | auth | latency | status_code`

#### 💳 Payment (port 8002 → internal 5000)
- **Role**: Payment processing
- **Dependencies**: `database`
- **Behavior**: Calls database for persistence, adds processing time
- **Log Format**: `trace_id | payment | latency | status_code`

#### 🗄️ Database (port 8003 → internal 5000)
- **Role**: Data persistence layer
- **Dependencies**: None (leaf node)
- **Behavior**: Simulates DB operations with random latency (2ms–50ms)
- **Log Format**: `trace_id | database | latency | status_code`

### Docker Configuration

Each service uses the same Dockerfile pattern:

```dockerfile
FROM python:3.11-slim
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
CMD ["python", "app.py"]
```

**Key points:**
- `curl` is installed for Docker health checks
- Slim Python image for minimal footprint
- Health checks: `curl -f http://localhost:5000/health`
- Health check interval: 5s, timeout: 3s, retries: 3

---

## 🧰 Controller Layer

The controller layer is the brain of the system. Each component is independent and config-driven.

### config_loader.py — Configuration Engine

The foundational module that all others depend on.

```python
# Core API
load_config()           → dict    # Raw YAML as dictionary
get_services()          → list    # ['gateway', 'auth', 'payment', 'database']
get_service_port(svc)   → int     # Internal port
get_service_port(svc, external=True)  → int  # External port
get_dependencies(svc)   → list    # ['auth', 'payment'] for gateway
get_dependency_order()  → list    # Topological sort: ['database', 'auth', ...]
get_thresholds()        → dict    # {latency: 2.0, cooldown: 10, ...}
get_ml_config()         → dict    # {window_size: 8, epochs: 200, ...}
get_path(key)           → str     # File paths from config
get_dashboard_config()  → dict    # {host: '0.0.0.0', port: 9000}
get_env_vars(svc)       → dict    # Environment variables for service
```

**Topological Sort**: Uses Kahn's algorithm to compute safe restart order, ensuring dependencies start before dependents.

### service_registry.py — Service Discovery

Dynamic service status through two channels:

```
Channel 1: Docker API
  └── List containers → filter by project name → extract ports, IDs

Channel 2: HTTP Health Checks
  └── GET /health on each service → measure latency, status code
```

**Output** (per service):
```json
{
  "healthy": true,
  "latency": 0.023,
  "status_code": 200,
  "running": true,
  "container_id": "a1b2c3d4e5f6"
}
```

**Fallback**: If Docker API is unavailable (e.g., no socket access), falls back to HTTP-only checks using config port mappings.

### telemetry_collector.py — Log Aggregation

Scans service log directories and parses structured log lines:

```
Input:  logs/gateway/gateway.log
        logs/auth/auth.log
        ...

Parse:  trace_id|service_name|latency|status_code

Output: telemetry_dataset.csv
        telemetry_dataset.json
```

**Features:**
- Auto-discovers log directories from config
- Handles malformed lines gracefully
- Outputs both CSV (for ML) and JSON (for API)

### dataset_builder.py — Feature Engineering

Adds failure labels to the telemetry data:

```python
# A request is labeled as "failure" if:
#   latency > threshold (default: 2.0s)  OR  status_code >= 500

df['failure'] = ((df['latency'] > threshold) | (df['status_code'] >= 500)).astype(int)
```

**Output**: `ml_dataset.csv` with columns: `trace_id, service, latency, status_code, failure`

### window_generator.py — Sequence Builder

Creates sliding-window datasets for LSTM training:

```
For window_size=8:

  Input row:  [latency, status_code, failure]
  
  Window:     [row_t-7, row_t-6, ..., row_t-1]  →  label: row_t.failure
  
Per service: lstm_datasets/lstm_gateway.csv
             lstm_datasets/lstm_auth.csv
             ...
```

### train_lstm_per_service.py — Model Training

Trains one LSTM model per service:

```
Architecture:
  Input(3 features) → LSTM(hidden=8) → Linear(8→1) → Sigmoid → Probability

Training:
  - Loss: BCELoss (binary cross-entropy)
  - Optimizer: Adam (lr=0.005)
  - Epochs: 200
  - Train/Test split: 80/20
  
Output:
  models/lstm_gateway.pth
  models/lstm_auth.pth
  models/lstm_payment.pth
  models/lstm_database.pth
```

### rca_engine.py — Root Cause Analysis

Determines the true source of cascading failures:

```
Algorithm:
  1. For each service in dependency order (deepest first):
     a. Load LSTM model + latest data window
     b. Predict failure probability
     c. If probability > threshold (0.7): mark as failing
  
  2. Root cause = first failing service in dependency order
     (because dependency chain: if database fails → payment fails → gateway fails,
      database is the root cause)
```

### healing_engine.py — Recovery Engine

Executes healing with safety mechanisms:

```
Healing Cycle:
  1. Check all service health
  2. Identify unhealthy services
  3. Compute restart order (topological sort)
  4. For each service (dependency-first):
     a. Check cooldown timer (skip if too recent)
     b. Attempt restart via Docker CLI
     c. Wait and verify recovery
     d. Retry up to max_retries
     e. Log result to healing_actions.log
```

**Cascade Restart**: If database is down, restarts: `database → payment → gateway`

**Audit Log Entry**:
```json
{
  "timestamp": "2026-02-19T18:15:00",
  "action": "restart",
  "service": "database",
  "result": "success",
  "details": "Container restarted, health check passed"
}
```

### auto_healer.py — Continuous Monitor

Standalone script or dashboard-integrated thread:

```
Loop (every N seconds):
  1. Health check all services
  2. If any unhealthy:
     a. Log detection
     b. Run healing cycle
     c. Record result
  3. Sleep for interval
```

---

## 🧠 ML Pipeline

### Model Architecture

```
┌─────────────┐     ┌──────────────┐     ┌───────────┐     ┌─────────┐
│ Input        │────→│ LSTM Layer   │────→│ Linear    │────→│ Sigmoid │
│ (3 features  │     │ (hidden=8)   │     │ (8 → 1)   │     │ (0-1)   │
│  × 8 steps)  │     │              │     │           │     │         │
└─────────────┘     └──────────────┘     └───────────┘     └─────────┘

Input Features (per timestep):
  1. latency     - response time in seconds
  2. status_code - HTTP status (200, 500, etc.)
  3. failure     - binary label (0 or 1)

Output: probability of failure in next timestep
```

### Training Data Flow

```
Step 1: telemetry_collector.py
        Logs → telemetry_dataset.csv (raw telemetry)

Step 2: dataset_builder.py
        telemetry_dataset.csv → ml_dataset.csv (with failure labels)

Step 3: window_generator.py
        ml_dataset.csv → lstm_datasets/lstm_*.csv (sliding windows)

Step 4: train_lstm_per_service.py
        lstm_*.csv → models/lstm_*.pth (trained PyTorch models)
```

### Live Prediction (Dashboard)

When LSTM models are not available, the dashboard computes failure probability from 4 real-time factors:

```
Factor 1: Latency Score (0–40%)
  ratio = current_latency / latency_threshold
  score = min(ratio × 0.4, 0.4)

Factor 2: Health Status (0 or 35%)
  score = 0.35 if unhealthy, else 0.0

Factor 3: Failure Streak (0–15%)
  score = min(consecutive_failures × 0.05, 0.15)

Factor 4: Dependency Health (0–10%)
  score = (unhealthy_deps / total_deps) × 0.10

Final = Factor1 + Factor2 + Factor3 + Factor4 + jitter(±2%)
```

When LSTM models **are** available, the final probability is blended:
```
final = 0.6 × LSTM_prediction + 0.4 × live_probability
```

---

## 🖥️ Dashboard & APIs

### Backend Architecture

```python
dashboard.py
├── Page Route
│   └── /                    → renders dashboard.html
├── Status APIs
│   ├── /api/status          → registry.get_all_status()
│   ├── /api/config          → system configuration
│   ├── /api/predictions     → live failure predictions + history
│   ├── /api/healing-log     → parsed healing_actions.log
│   └── /api/telemetry-summary → per-service aggregates
├── Control APIs
│   ├── /api/inject          → relay to service /inject endpoint
│   ├── /api/heal            → run healing_cycle()
│   ├── /api/restart         → restart specific container
│   └── /api/auto-healer/*   → start/stop/status of background thread
└── Background Thread
    └── auto_healer_loop()   → continuous health monitoring
```

### Frontend Components

```
dashboard.html
├── Header         — system status badge, refresh timer
├── Control Panel  — healing trigger, auto-healer controls
├── Service Cards  — per-service health, metrics, injection buttons
├── Dep Graph      — dependency chain with health indicators
├── Predictions    — animated ring gauges, sparkline charts, risk badges
└── Healing Log    — timestamped action entries
```

### Prediction Visualization

| Component | Description |
|-----------|-------------|
| **Ring Gauge** | SVG animated circle showing failure probability 0–100% |
| **Sparkline** | Rolling 30-point SVG chart of probability over time |
| **Risk Badge** | Color-coded: ✅ STABLE (< 40%) / ⚡ WARNING (40–70%) / ⚠️ CRITICAL (> 70%) |
| **Source Tag** | Shows `📡 Live` or `🧠 LSTM+Live` indicating data source |
| **Metric Strip** | Latency, health, failure count, model status |

### Auto-Refresh Cycle

```
Every 5 seconds:
  1. GET /api/status         → update service cards
  2. GET /api/config         → update dependency graph
  3. GET /api/predictions    → update gauges + sparklines
  4. GET /api/healing-log    → update log entries
  5. GET /api/auto-healer/status → update auto-healer indicator
```

---

## 🔄 Self-Healing Workflow

### Complete Sequence Diagram

```
┌──────────┐  ┌───────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐
│ Dashboard │  │  Registry │  │   RCA    │  │  Healer  │  │  Docker  │
└────┬─────┘  └─────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘
     │              │              │              │              │
     │  health?     │              │              │              │
     │──────────────→              │              │              │
     │              │  GET /health │              │              │
     │              │──────────────────────────────────────────→│
     │              │              │              │              │
     │              │  TIMEOUT!    │              │              │
     │              │←─────────────────────────────────────────│
     │              │              │              │              │
     │  unhealthy!  │              │              │              │
     │←─────────────│              │              │              │
     │              │              │              │              │
     │  analyze     │              │              │              │
     │─────────────────────────────→              │              │
     │              │              │              │              │
     │              │              │  predict     │              │
     │              │              │  (LSTM)      │              │
     │              │              │              │              │
     │              │              │  root_cause  │              │
     │              │              │  = database  │              │
     │              │              │──────────────→              │
     │              │              │              │              │
     │              │              │              │  restart     │
     │              │              │              │──────────────→
     │              │              │              │              │
     │              │              │              │  verify      │
     │              │              │              │──────────────→
     │              │              │              │  healthy!    │
     │              │              │              │←─────────────│
     │              │              │              │              │
     │  healed! ✅  │              │              │              │
     │←────────────────────────────────────────────              │
     │              │              │              │              │
```

### Failure Scenarios

#### Scenario 1: Database Latency Injection

```
1. User clicks "💉 Latency" on database card
2. Database /inject?type=latency sets FAILURE_MODE="latency"
3. Database requests now take 4+ seconds
4. Health check latency > threshold (2s)
5. Dashboard prediction gauge rises: green → amber → red
6. Auto-healer detects unhealthy database
7. Healer restarts: database → payment → gateway
8. Database resets FAILURE_MODE to "normal" (fresh container)
9. Health checks pass, gauges return to green
```

#### Scenario 2: Crash Cascade

```
1. Database crash → container exits
2. Docker restarts container (restart: unless-stopped)
3. During restart, payment fails (can't reach database)
4. Gateway also fails (payment dependency down)
5. All 3 services show unhealthy
6. RCA traces: gateway → payment → database (root cause)
7. Healer waits for database health, then cascades restart
8. System stabilizes in dependency order
```

---

## ⚙️ Configuration Reference

### config.yaml — Full Schema

```yaml
# ─── Service Definitions ───
services:
  <service_name>:
    port: <int>              # Internal container port (usually 5000)
    external_port: <int>     # Host-mapped port (8000, 8001, etc.)
    dependencies: [<list>]   # Services this depends on
    env:                     # Environment variables passed to container
      <KEY>: <VALUE>

# ─── Failure Thresholds ───
thresholds:
  latency: <float>           # Seconds — above this = anomaly (default: 2.0)
  failure_probability: <float>  # LSTM prediction threshold (default: 0.7)
  cooldown_seconds: <int>    # Wait between restart attempts (default: 10)
  max_retries: <int>         # Max restart attempts per service (default: 3)

# ─── ML Hyperparameters ───
ml:
  window_size: <int>         # LSTM sliding window size (default: 8)
  hidden_size: <int>         # LSTM hidden layer neurons (default: 8)
  epochs: <int>              # Training epochs (default: 200)
  learning_rate: <float>     # Adam optimizer LR (default: 0.005)
  test_split: <float>        # Test set fraction (default: 0.2)

# ─── File Paths ───
paths:
  telemetry_output: <str>    # Raw telemetry CSV path
  ml_dataset: <str>          # Labeled dataset CSV path
  lstm_datasets_dir: <str>   # Per-service LSTM dataset directory
  models_dir: <str>          # Trained model directory
  healing_log: <str>         # Healing audit log path

# ─── Dashboard Settings ───
dashboard:
  host: <str>                # Bind address (default: "0.0.0.0")
  port: <int>                # Dashboard port (default: 9000)
```

---

## 🚀 Deployment Guide

### Development (Local)

```bash
# 1. Start services
docker-compose up --build -d

# 2. Start dashboard
cd controller && python dashboard.py

# 3. Open http://localhost:9000
```

### Environment Variables

Services receive these from Docker Compose (via `config.yaml`):

| Variable | Service | Purpose |
|----------|---------|---------|
| `SERVICE_NAME` | All | Identifies the service in logs |
| `SERVICE_PORT` | All | Port to listen on (usually 5000) |
| `LOG_DIR` | All | Log file directory inside container |
| `AUTH_URL` | Gateway | URL to auth service |
| `PAYMENT_URL` | Gateway | URL to payment service |
| `DATABASE_URL` | Payment | URL to database service |

### Port Mapping

| Service | Internal | External (Host) |
|---------|----------|-----------------|
| Gateway | 5000 | 8000 |
| Auth | 5000 | 8001 |
| Payment | 5000 | 8002 |
| Database | 5000 | 8003 |
| Dashboard | 9000 | 9000 |

---

## 🔧 Development Guide

### Adding a New Service

1. **Config**: Add to `config.yaml`:
   ```yaml
   services:
     cache:
       port: 5000
       external_port: 8004
       dependencies: []
   ```

2. **Code**: Create `services/cache/app.py` following the Flask template pattern with `/`, `/health`, `/status`, `/inject` routes

3. **Docker**: Add to `docker-compose.yml`:
   ```yaml
   cache:
     build: ./services/cache
     ports: ["8004:5000"]
     volumes: ["./logs/cache:/app/logs"]
     healthcheck:
       test: ["CMD", "curl", "-f", "http://localhost:5000/health"]
   ```

4. **Deploy**: `docker-compose up --build -d cache`

5. **Verify**: The dashboard automatically discovers the new service

### Running Individual Pipeline Steps

```bash
cd controller

# Collect fresh telemetry
python telemetry_collector.py

# Rebuild ML dataset
python dataset_builder.py

# Generate training windows
python window_generator.py

# Retrain models
python train_lstm_per_service.py

# Test RCA
python rca_engine.py

# Run healing
python healing_engine.py
```

---

## 📊 Monitoring & Observability

### Log Locations

| Log | Path | Content |
|-----|------|---------|
| Service Logs | `logs/<service>/<service>.log` | Runtime request traces |
| Healing Log | `controller/healing_actions.log` | Healing action audit trail |
| Telemetry | `controller/telemetry_dataset.csv` | Aggregated telemetry |
| ML Dataset | `controller/ml_dataset.csv` | Labeled training data |

### Health Check Endpoints

All services expose `/health`:
```json
{"status": "healthy"}
```

Docker uses these for:
- Container health status (`docker ps` → healthy/unhealthy)
- Automatic restart decisions
- Service registry health mapping

---

<p align="center">
  <b>📖 Self-Healing System Documentation</b><br>
  <i>Version 1.0 — February 2026</i>
</p>
