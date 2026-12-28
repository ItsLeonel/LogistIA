from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from app.schemas.order_schema import OrderRequestSchema, OrderResponseSchema
from app.services.order_service import (
    process_order, list_orders, get_status, generate_dispatch_plan,
    update_order_status, EventConflict,
)
from app.services.inventory_service import list_inventory

router = APIRouter(prefix="/api", tags=["Orders"])


class OrderStatusUpdateSchema(BaseModel):
    estado: str


@router.post("/orders", response_model=OrderResponseSchema)
def create_order(order: OrderRequestSchema,
                 idempotency_key: str | None = Header(default=None, max_length=128)):
    try:
        return process_order(order.message, f"api:{idempotency_key}" if idempotency_key else None)
    except EventConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/orders")
def get_orders():
    return {"orders": list_orders()}


@router.get("/status")
def status():
    return get_status()


@router.post("/dispatch/plan")
def dispatch_plan():
    return generate_dispatch_plan()


@router.patch("/orders/{order_id}/status")
def update_status(order_id: int, payload: OrderStatusUpdateSchema):
    try:
        order = update_order_status(order_id, payload.estado)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if order is None:
        raise HTTPException(404, "Pedido no encontrado")
    return order


@router.get("/inventory")
def get_inventory():
    return {"inventory": list_inventory()}
