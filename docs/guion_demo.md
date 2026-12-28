# Portfolio demo script (3–5 minutes)

1. **Problem:** logistics orders arrive as unstructured messages; manual retyping creates errors and slows dispatch.
2. **Architecture:** show exported n8n workflows, FastAPI OpenAPI, Ollama and SQLite. Explain why orchestration and business rules are separate.
3. **Live deterministic demo:** seed synthetic catalog, import Manual API demo and register an order. Show the structured response, extraction source and inventory change on Streamlit.
4. **Reliability:** using the API example in README, resend the same Idempotency-Key and show that the order ID and stock do not change. Try a quantity higher than available and show rejection.
5. **Automation:** optionally configure your own Telegram credential and customer ID. Show the normalized event, HTTP response and bot reply; run the low-stock workflow. Explain the daily schedule and sanitized error workflow.
6. **AI:** with Qwen pulled, submit an incomplete or less predictable order; inspect output and extraction source. Stop Ollama deliberately and show manual-review fallback. Do not claim model accuracy from this demo.
7. **Quality:** run the Python and JavaScript automated suites and explain concurrent stock reservation and rollback tests. State which integrations were tested live versus mocked.

Use synthetic data and hide API keys, bot tokens, chat IDs and real customer information in recordings.
