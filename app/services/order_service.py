"""Hybrid extraction followed by transactional order registration."""
import hashlib
import json
import os
import time
from contextlib import closing

from app.core.database import (
    get_connection, save_order, get_all_orders, get_status_summary,
    update_order_status as update_order_status_db,
)
from app.services.llm_service import extract_order_from_text, is_valid_order_message, empty_non_order
from app.services.validation_service import validate_order
from app.services.priority_service import calculate_priority
from app.services.rule_extractor_service import extract_order_with_rules
from app.services.inventory_service import reserve_inventory
from app.services.routing_service import generate_route


class EventConflict(ValueError):
    pass


def extract_order(message: str, actor: dict | None = None) -> dict:
    start = time.perf_counter()
    if not is_valid_order_message(message):
        order, source = empty_non_order(message), "non_order"
    else:
        rules = extract_order_with_rules(message)
        order, source = rules, "rules"
        if actor:
            rules.update(cliente=actor["nombre"], zona=actor.get("zona") or rules.get("zona"),
                         direccion=actor.get("direccion") or rules.get("direccion"))
        valid, _ = validate_order(rules)
        if not valid and os.getenv("LLM_ENABLED", "true").lower() == "true":
            candidate = extract_order_from_text(message)
            # Preserve information from rules if the model is unavailable or malformed.
            if candidate.get("extraction_error"):
                source = "rules_fallback"
                order = rules
                order["extraction_error"] = candidate["extraction_error"]
            else:
                order, source = candidate, "ollama"
    order["extraction_source"] = source
    order["extraction_latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return order


def _existing_event(conn, event_id, fingerprint):
    if event_id is None:
        return None
    row = conn.execute("SELECT fingerprint, response_json FROM automation_events WHERE event_id=?",
                       (event_id,)).fetchone()
    if not row:
        return None
    if row["fingerprint"] != fingerprint:
        raise EventConflict("El identificador ya se utilizó con otro mensaje")
    return json.loads(row["response_json"]) | {"replayed": True}


def process_order(message: str, event_id: str | None = None, *, actor: dict | None = None) -> dict:
    # Scope the identity to the authenticated sender, never arbitrary content.
    fingerprint = hashlib.sha256(json.dumps(
        [message, actor["telegram_id"] if actor else None], ensure_ascii=False
    ).encode()).hexdigest()
    with closing(get_connection()) as conn:
        prior = _existing_event(conn, event_id, fingerprint)
        if prior is not None:
            return prior

    order = extract_order(message, actor)
    if actor and order["estado"] != "mensaje_no_pedido":
        order["cliente"] = actor["nombre"]
        order["zona"] = actor.get("zona") or order.get("zona")
        order["direccion"] = actor.get("direccion") or order.get("direccion")

    with closing(get_connection()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        prior = _existing_event(conn, event_id, fingerprint)
        if prior is not None:
            return prior
        if order["estado"] != "mensaje_no_pedido":
            valid, errors = validate_order(order)
            order["errores"] = errors or None
            if order.get("extraction_error"):
                order["errores"] = (order["errores"] or []) + ["IA no disponible; revisión requerida"]
                valid = False
            order["estado"] = "recibido" if valid else "pendiente_datos"
            order["score_prioridad"] = calculate_priority(order)
            if valid:
                stock_errors = reserve_inventory(order["productos"], conn)
                if stock_errors:
                    order.update(estado="rechazado_stock", errores=stock_errors, id=None)
                else:
                    order.update(save_order(order, conn))
            else:
                order.update(save_order(order, conn))
        order["replayed"] = False
        if event_id:
            conn.execute("INSERT INTO automation_events(event_id,fingerprint,response_json) VALUES(?,?,?)",
                         (event_id, fingerprint, json.dumps(order, ensure_ascii=False)))
        # No message text, personal data or model responses in logs.
        conn.execute("INSERT INTO logs(event,detail) VALUES(?,?)",
                     ("ORDER_PROCESSED", json.dumps({
                         "order_id": order.get("id"), "estado": order["estado"],
                         "extractor": order["extraction_source"],
                         "latency_ms": order["extraction_latency_ms"],
                     })))
        return order


def list_orders() -> list[dict]:
    return get_all_orders()


def get_status() -> dict:
    return get_status_summary()


def generate_dispatch_plan() -> dict:
    ready = sorted((o for o in get_all_orders() if o["estado"] == "listo_para_despacho"),
                   key=lambda o: (-int(o.get("score_prioridad") or 0), o["id"]))
    zones = list(dict.fromkeys(o["zona"] for o in ready if o.get("zona")))
    route = generate_route(os.getenv("DEFAULT_WAREHOUSE_ZONE", "El Girón"), zones)
    return {"total_orders": len(ready), "route": route,
            "message": "Estimación de despacho; no modifica estados"}


def update_order_status(order_id: int, estado: str) -> dict | None:
    if estado not in {"recibido", "pendiente_datos", "listo_para_despacho", "planificado",
                      "en_ruta", "entregado", "cancelado"}:
        raise ValueError("Estado inválido")
    return update_order_status_db(order_id, estado)
