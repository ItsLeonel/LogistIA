# Architecture and design decisions

## Components

| Component | Responsibilities | Boundary |
|---|---|---|
| n8n | Triggers, payload normalization, scheduled alerts, HTTP retries, error routing | Does not own inventory |
| FastAPI | Contract validation, service auth, trusted sender role, use cases and business responses | Only service callers with shared key |
| Rule extractor | Fast extraction of predictable Spanish order patterns | No side effects |
| Ollama | Structured extraction for incomplete rule result | No direct database access |
| SQLite | Catalog, users, orders, event deduplication, stock and logs | One atomic writer transaction |
| Streamlit | Operational view and order registration via API | No direct DB reads |

## Sequence: Telegram order

```mermaid
sequenceDiagram
    actor C as Customer
    participant N as n8n
    participant A as FastAPI
    participant L as Ollama
    participant D as SQLite
    C->>N: Private text update
    N->>N: Normalize update_id/chat/sender
    N->>A: POST /api/automation/telegram + API key
    A->>D: Authenticate sender role / look up event
    alt Event already recorded
        D-->>A: Cached result
    else New event
        A->>A: Rules + profile context
        opt Incomplete data
            A->>L: Extract structured JSON
            L-->>A: Candidate or failure
        end
        A->>A: Validate candidate and quantities
        A->>D: BEGIN IMMEDIATE
        A->>D: Recheck event, aggregate stock and persist
        D-->>A: COMMIT (or rollback on error)
    end
    A-->>N: Status + safe reply
    N-->>C: Telegram confirmation
```

The double event check handles concurrent identical requests while keeping model inference outside the write transaction. The event fingerprint detects accidental reuse with different data. Order and reservation commit together; out-of-stock or incomplete requests do not decrement inventory.

## Observability and privacy

The extraction source (rules, ollama, rules_fallback or non_order), elapsed milliseconds, order ID and business outcome are stored in logs. The app does not log raw Telegram messages in log details. Orders still contain business/customer data, and event results retain order content for idempotency; access to the SQLite volume must be restricted. n8n exports disable saved manual/success/error execution data. Review retention settings before using real personal data.

## Limitations and future production work

- Shared key is service-to-service authentication, not a multi-tenant identity solution. Restrict API and dashboard to private access; use a proper gateway, TLS and real staff authentication for deployment.
- SQLite supports one writer; move to PostgreSQL and a durable queue/outbox for higher traffic and guaranteed notification delivery.
- Introduce explicit order lifecycle transitions, stock-release compensation on cancellation and inventory audit movements before using this in real operations.
- Fuzzy matching is only a prototype; review ambiguous results and use canonical SKUs for real inventory.
- Model evaluation: run a held-out labelled dataset against the real model and record field-level precision/recall, latency, failure modes and hallucinations; never use offline mock results as real-model accuracy.
- Routing is an estimate and not a vehicle-routing solver.
