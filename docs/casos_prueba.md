# Quality verification

Run: `python -m unittest discover -s tests -p test_portfolio.py -v` and `node --test tests/workflow_nodes.test.cjs`.

This suite initializes a fresh temporary SQLite database before each API test and uses synthetic catalog and sender IDs. It exercises real API, persistence, inventory and routing code; Ollama is mocked for the fallback/success tests.

| Area | Cases |
|---|---|
| Authentication | Public health, protected API, Telegram role authorization |
| Orders | Full order, missing data, non-order, unregistered product, partial extraction |
| Transactionality | Aggregate quantities, stock rollback on persistence exception, concurrent orders |
| Idempotency | Same key replay, conflicting key, concurrent retries |
| AI | Rules path, simulated successful model output, simulated unavailability, malformed JSON, ungrounded model quantity |
| Operations | Low-stock alerts, status errors, local dispatch routing, seed idempotency |
| Workflow contracts | Valid exports, inactive by default, no credentials, existing graph targets |
| n8n Code nodes | Private-event normalization, groups/bots/mismatches rejected, invalid input filtered, item pairing, stock filtering, error data sanitization |

**Verified in the development environment:** 23 Python tests and 7 JavaScript tests passed (30 total). Docker, live Telegram, n8n activation and real Ollama inference were not executed; see the runbook for manual acceptance.

Existing `tests/casos_evaluacion*.json` files and historical metrics are retained as team evidence, not claimed as current validation. The original evaluation script writes real orders to the target API; run only in a disposable environment, reset stock between measured runs, and provide a valid service key.
