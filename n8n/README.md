# n8n automation runbook

## Import and configure

Start the API and seed the demo catalog before testing. Import JSON files from the n8n editor; the workflow names are listed in the root README. All imports are inactive by default.

1. Create a **Header Auth** credential: header `X-API-Key`, value from `LOGISTIA_API_KEY`. Select it in every HTTP Request node. Do not enter the secret into workflow expressions or export it.
2. All URLs use `http://api:8000` for Compose. If n8n runs directly on the same host as FastAPI, change them to `http://127.0.0.1:8000`.
3. Run **Manual API demo**. Check the returned order and extraction source; this is a real database mutation, so do not repeatedly execute it in production.
4. Create a Telegram Bot credential using your own bot token. Choose it in the Telegram Trigger and every Telegram reply/notification node. For incoming events Telegram requires a publicly reachable HTTPS webhook; set `WEBHOOK_URL` before starting n8n and configure your HTTPS reverse proxy. Do not expose the unauthenticated n8n editor publicly.
5. Register your numeric Telegram user ID explicitly; do not use another person's ID:

```bash
docker compose exec api python seed_db.py --telegram-id YOUR_ID --role cliente --name "Demo Customer" --zone "Cumbayá"
```

For an operator use `--role duenio` or `--role bodega`. The bot accepts private text updates only. The service key authenticates n8n, and the backend separately checks the trusted Telegram user ID and role. Do not expose the automation endpoint to untrusted callers or share its key.
6. In stock alert and error handler workflows, replace the marked chat ID with your own private operator/warehouse chat ID.
7. In each operational workflow's settings, select **LogistIA | Automation error handler** as its Error Workflow; save before activation. Test manually first. The stock alert repeats daily when levels remain below threshold; no per-product alert suppression is implemented.
8. Activate the desired workflow only after testing. A Telegram bot token supports only one active webhook, so use a separate bot for staging and production.

## Demonstration checklist

| Action | Expected behavior |
|---|---|
| Send `Necesito 2 laptops Lenovo` from approved customer | Order registered using customer/zone profile |
| Repeat same update ID in a controlled API test | Same order ID; no new stock decrement |
| Send `Necesito 999 laptops Lenovo` | Rejected, no stock decrease |
| Unknown or disabled user | Denied |
| Customer sends `/estado` or `/planificar` | Denied |
| Warehouse sends `/stock` | Stock-low summary |
| Run low-stock workflow after demo seed | Alert includes Cable HDMI |
| Stop Ollama and submit incomplete request | Pending manual review, no inventory decrement |
| Force a failed HTTP request in an activated workflow | Error Workflow sends incident metadata (requires configured Telegram node) |

## Workflow design

- **Telegram:** Trigger → Code validation/normalization → HTTP Request (header credential, bounded retries) → Telegram reply. Retry safety is tied to the Telegram update ID in SQLite. A duplicate notification can still occur if Telegram delivers the response but n8n loses its acknowledgement.
- **Stock:** Schedule Trigger → authenticated GET → Code filter → Telegram notification. The daily schedule uses Quito time.
- **Error:** Error Trigger → sanitized incident → Telegram. No raw exception payloads, credentials or customer message text are included.
- **Manual:** Manual Trigger → synthetic payload → authenticated POST. No auto-retry on this intentionally non-idempotent demo.
- Workflow definitions are generated deterministically with `python scripts/generate_workflows.py`. No secrets or real chat IDs are generated.

## Troubleshooting

- **401:** Header Auth credential does not match API environment.
- **503:** API key is missing. Configure it and restart the API.
- **Connection refused:** Use the correct URL for n8n's network namespace; localhost inside a container refers to that container.
- **Unknown user:** Register the trusted private Telegram ID and check its role.
- **Ollama unavailable:** Pull the model and ensure its URL is reachable, or set `LLM_ENABLED=false` for deterministic demo mode.
- **Bot doesn't receive messages:** Check the public HTTPS webhook, bot credential, and that another workflow is not using the same bot.
