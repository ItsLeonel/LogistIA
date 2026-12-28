"""n8n contracts: trusted Telegram ingress and operational summaries."""
from contextlib import closing
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.core.database import get_connection
from app.services.inventory_service import list_inventory
from app.services.order_service import process_order, get_status, generate_dispatch_plan, EventConflict

router = APIRouter(prefix="/api/automation", tags=["n8n Automation"])


class TelegramEvent(BaseModel):
    update_id: int = Field(ge=0)
    sender_id: str = Field(pattern=r"^[0-9]{1,20}$")
    chat_id: str = Field(pattern=r"^[0-9]{1,20}$")
    chat_type: Literal["private"]
    text: str = Field(min_length=1, max_length=2000)


@router.post("/telegram")
def telegram(event: TelegramEvent):
    if event.sender_id != event.chat_id:
        raise HTTPException(403, "Solo conversaciones privadas")
    with closing(get_connection()) as conn:
        row = conn.execute(
            "SELECT telegram_id,nombre,rol,zona,direccion FROM usuarios "
            "WHERE telegram_id=? AND activo=1", (event.sender_id,)
        ).fetchone()
    if row is None:
        return {"status": "denied", "reply": "Usuario no autorizado. Contacta al administrador."}
    actor = dict(row)
    words = event.text.strip().split()
    if not words:
        return {"status": "ignored", "reply": "Escribe un mensaje o usa /ayuda."}
    command = words[0].split("@")[0].lower()
    if command in {"/start", "/ayuda"}:
        return {"status": "help", "reply": (
            "LogistIA | Envía tu pedido con cantidades y productos." if actor["rol"] == "cliente"
            else "LogistIA | /estado · /stock · /planificar (según permisos)."
        )}
    if command == "/estado" and actor["rol"] in {"duenio", "bodega"}:
        return {"status": "summary", "reply": "Estado de pedidos:\n" + "\n".join(
            f"{key}: {value}" for key, value in get_status().items())}
    if command == "/stock" and actor["rol"] in {"duenio", "bodega"}:
        alerts = [p for p in list_inventory() if p["stock_bajo"]]
        return {"status": "stock", "reply": "Stock bajo:\n" + (
            "\n".join(f"{p['nombre']}: {p['stock']}" for p in alerts) or "Sin alertas")}
    if command == "/planificar" and actor["rol"] == "duenio":
        route = generate_dispatch_plan()
        return {"status": "plan", "reply": f"Pedidos listos: {route['total_orders']} | "
                f"Distancia estimada: {route['route']['total_distance_km']} km"}
    if command.startswith("/") or actor["rol"] != "cliente":
        return {"status": "denied", "reply": "Comando no disponible para tu rol. Usa /ayuda."}
    try:
        result = process_order(event.text, f"telegram:{event.update_id}", actor=actor)
    except EventConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    labels = {"recibido": "Pedido registrado", "pendiente_datos": "Pedido pendiente de revisión",
              "rechazado_stock": "Pedido rechazado por inventario", "mensaje_no_pedido": "No detecté un pedido"}
    state = result["estado"]
    reply = labels.get(state, "Pedido procesado")
    if result.get("id"):
        reply += f" · #{result['id']}"
    if result.get("errores"):
        reply += "\n" + "\n".join(result["errores"])
    return {"status": state, "reply": reply[:3500], "order_id": result.get("id"),
            "replayed": result["replayed"], "extractor": result["extraction_source"],
            "latency_ms": result["extraction_latency_ms"]}


@router.get("/stock-alerts")
def stock_alerts():
    alerts = [p for p in list_inventory() if p["stock_bajo"]]
    return {"alert_count": len(alerts), "items": alerts,
            "message": ("⚠️ Stock bajo LogistIA:\n" + "\n".join(
                f"{p['sku']} · {p['nombre']}: {p['stock']} (mín. {p['stock_minimo']})"
                for p in alerts))[:3500] if alerts else "Sin alertas de stock"}
