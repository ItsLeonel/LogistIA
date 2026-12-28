"""Deterministic validation before any inventory mutation."""
import math


def validate_order(order: dict) -> tuple[bool, list[str]]:
    errors = []
    if order.get("parse_incomplete"):
        errors.append("Texto de productos parcialmente interpretado; requiere revisión")
    for field in ("cliente", "zona"):
        if not isinstance(order.get(field), str) or not order[field].strip():
            errors.append(f"Falta {field}")
    products = order.get("productos")
    if not isinstance(products, list) or not products:
        errors.append("Faltan productos")
        products = []
    for product in products:
        if not isinstance(product, dict):
            errors.append("Producto inválido")
            continue
        if not isinstance(product.get("nombre"), str) or not product["nombre"].strip():
            errors.append("Falta nombre del producto")
        quantity = product.get("cantidad")
        if (not isinstance(quantity, (int, float)) or isinstance(quantity, bool)
                or not math.isfinite(quantity) or quantity <= 0 or quantity % 1):
            errors.append("Cantidad debe ser un entero positivo")
        if not product.get("unidad"):
            errors.append("Falta unidad del producto")
    return not errors, errors
