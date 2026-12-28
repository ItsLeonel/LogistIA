# LogistIA · Intelligent logistics automation

[![LogistIA quality checks](https://github.com/ItsLeonel/LogistIA/actions/workflows/quality.yml/badge.svg?branch=main)](https://github.com/ItsLeonel/LogistIA/actions/workflows/quality.yml)

**From natural-language orders to validated inventory operations — orchestrated with n8n.**

LogistIA is a collaborative software engineering project that turns incoming Telegram messages into structured logistics orders, checks product availability, records them in SQLite and returns an operational response. It combines low-code orchestration, deterministic business rules and a local LLM without giving the model direct write access to inventory.

[Architecture](docs/arquitectura.md) · [n8n setup](n8n/README.md) · [Demo](docs/guion_demo.md) · [Quality](docs/casos_prueba.md) · [API docs](http://localhost:8000/docs)

## What it demonstrates

| Competency | Evidence in this repository |
|---|---|
| **n8n automation** | Telegram trigger, Code nodes, authenticated HTTP requests, scheduled stock alerts, error-trigger workflow, workflow exports |
| **Applied AI** | Rules-first extraction, structured JSON from Ollama/Qwen, deterministic validation, fallback to human review and measured extraction latency |
| **Backend engineering** | FastAPI, Pydantic contracts, OpenAPI, SQLite initialization and service authentication |
| **Reliability** | Atomic inventory reservation, aggregate quantity validation, idempotency keys, concurrent request tests |
| **Data & operations** | Inventory, priority scoring, status summary, dispatch route estimates, Streamlit dashboard |
| **DevOps & QA** | Compose configuration, reproducible synthetic dataset, CI workflow, integration and contract tests |

## Architecture

```mermaid
flowchart LR
    T[Telegram] --> N[n8n: normalize & orchestrate]
    S[Daily schedule] --> N
    N -->|Authenticated HTTP| A[FastAPI]
    A --> R[Rules extractor]
    R -->|Incomplete| L[Ollama / Qwen]
    R --> V[Business validation]
    L --> V
    V -->|Valid| I[Atomic stock reservation]
    V -->|Incomplete| H[Pending review]
    I --> D[(SQLite)]
    H --> D
    A --> D
    A --> N --> T
    P[Streamlit dashboard] --> A
    E[n8n Error Trigger] --> O[Operator notification]
```

**Separation of concerns:** n8n controls when and how a workflow runs; FastAPI owns the business logic; the model extracts candidate data; SQLite enforces persistence. Models never call inventory tools or modify the database.

## Automation catalog

| Workflow | Trigger | Result |
|---|---|---|
| [Telegram order intake](n8n/workflow_logistia.json) | Private Telegram message | Role-aware commands and order intake; duplicate update protection |
| [Daily low-stock alert](n8n/workflows/daily_stock_alert.json) | 08:00, America/Guayaquil | Sends a warehouse alert only if products are below or at minimum stock |
| [Automation error handler](n8n/workflows/error_handler.json) | Error Trigger | Sends a minimal incident notification without message contents |
| [Manual API demo](n8n/workflows/manual_demo.json) | Manual | Submits one synthetic order through the same real API |

All exports start inactive and contain no credentials. See the [import and activation checklist](n8n/README.md).

## Quick start — Docker Compose

Requirements: Docker Engine with Compose, Git, and enough memory for an optional local LLM.

1. Copy `.env.example` to `.env`. Set unique random values for `LOGISTIA_API_KEY` and `N8N_ENCRYPTION_KEY` (for example, run `openssl rand -hex 32` twice). Never commit them.
2. Start the stack, populate the synthetic catalog and optionally download the model:

```bash
docker compose up -d --build
docker compose exec api python seed_db.py --demo
docker compose exec ollama ollama pull qwen2.5:3b
```

3. Open the dashboard at http://localhost:8501, API at http://localhost:8000/docs and n8n at http://localhost:5678.
4. Import the workflows and create a Header Auth credential with name `X-API-Key` and the value from `.env`. The internal API URL is `http://api:8000`. To run without Ollama, set `LLM_ENABLED=false` and recreate the API service.

### Manual API demo (no Telegram account required)

With the API running and the key loaded into your shell environment:

```bash
curl -s http://localhost:8000/health
curl -s -X POST http://localhost:8000/api/orders \
  -H "X-API-Key: $LOGISTIA_API_KEY" \
  -H "Idempotency-Key: portfolio-demo-001" \
  -H 'Content-Type: application/json' \
  -d '{"message":"DemoTech necesita 2 laptops Lenovo en Cumbayá urgente"}'
```

Expected: `estado: recibido`, two laptop units reserved, `extraction_source: rules`, a recorded order ID. Repeat **the same request**: the same ID returns with `replayed: true`, and stock remains unchanged. Use a new key only for an intentional new order.

## Local setup (without Docker)

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python seed_db.py --demo
uvicorn app.main:app --host 127.0.0.1 --port 8000
# In another terminal with the same environment and LOGISTIA_API_KEY:
streamlit run app.py
```

Set `LOGISTIA_API_KEY` before starting either process (e.g. PowerShell `$env:LOGISTIA_API_KEY="your-random-key"`; Bash `export LOGISTIA_API_KEY="your-random-key"`). The API does not load dotenv automatically outside Compose. Set `LLM_ENABLED=false` for the offline demo; otherwise run Ollama locally and pull the configured model. For local n8n replace the internal API base URL with `http://127.0.0.1:8000` if both run on the same host.

## Quality gates

```bash
python -m unittest discover -s tests -p test_portfolio.py -v
node --test tests/workflow_nodes.test.cjs
python -m compileall -q app app.py seed_db.py
python scripts/generate_workflows.py
```

**Verified locally: 23 Python tests + 7 JavaScript Code-node tests.** The integration suite uses isolated temporary databases and a simulated Ollama response, not external services. It covers authentication, repeated and concurrent requests, stock validation, atomic rollback, roles, fallback, routing and workflow structure.

## Project boundaries

- Educational/portfolio prototype, not a production logistics system.
- The catalog and demo users are synthetic and explicitly seeded. No real Telegram credentials are stored.
- Route distances are estimates; dispatch planning does not change order states. Cancellation/restocking, customer order-history authorization and production lifecycle policies require further work.
- Local LLM output is probabilistic; failures go to pending review rather than silently decrementing inventory. No real-model accuracy or throughput claim is made here.
- The current update was validated offline at API and workflow-structure level; live n8n activation, Telegram delivery, Ollama inference, Docker deployment and interactive dashboard require the user's runtime credentials and environment.

The original project is collaborative; see commit history for individual contributions. The portfolio enhancement builds on the team’s work, not a claim of individual authorship of every component.

<details>
<summary>Resumen en español</summary>

LogistIA automatiza pedidos de logística desde Telegram mediante n8n, FastAPI, reglas de negocio y un modelo local Qwen en Ollama. Valida inventario, registra pedidos y evita duplicaciones causadas por reintentos. Incluye alertas, panel operativo, documentación de despliegue y pruebas reproducibles. La demo no requiere Telegram para probar la API; para el bot real se necesitan credenciales propias y un webhook HTTPS.

</details>
