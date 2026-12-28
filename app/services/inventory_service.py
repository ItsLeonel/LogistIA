import math
from contextlib import closing
from app.core.database import get_connection
import re
from difflib import SequenceMatcher



def _normalize(text: str) -> str:
    if not text:
        return ""

    text = text.lower().strip()

    replacements = {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
        "ñ": "n",
        "-": " ",
        "_": " ",
        ".": " ",
        ",": " ",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    word_replacements = {
        "laptops": "laptop",
        "notebooks": "laptop",
        "computadoras": "laptop",
        "monitores": "monitor",
        "pantallas": "monitor",
        "impresoras": "impresora",
        "teclados": "teclado",
        "mouses": "mouse",
        "ratones": "mouse",
        "routers": "router",
        "ruters": "router",
        "discos": "disco",
        "cables": "cable",
    }

    words = re.sub(r"[^a-z0-9 ]", " ", text).split()
    words = [word_replacements.get(word, word) for word in words]

    aliases = {
        "tplink": "tp link",
        "tp-link": "tp link",
        "tp_link": "tp link",
        "logitec": "logitech",
        "sansung": "samsung",
        "hewlett": "hp",
        "packard": "hp",
    }

    text = " ".join(words)

    for old, new in aliases.items():
        text = text.replace(old, new)

    text = re.sub(r"\s+", " ", text).strip()
    return text


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _normalize(text))


def _similarity(a: str, b: str) -> float:
    norm_a = _normalize(a)
    norm_b = _normalize(b)

    compact_a = _compact(a)
    compact_b = _compact(b)

    if not norm_a or not norm_b:
        return 0.0

    if compact_a == compact_b:
        return 1.0

    if compact_a in compact_b or compact_b in compact_a:
        return 0.92

    return max(
        SequenceMatcher(None, norm_a, norm_b).ratio(),
        SequenceMatcher(None, compact_a, compact_b).ratio(),
    )


def find_product_by_name(product_name: str, conn) -> dict | None:
    rows = conn.execute("""
        SELECT p.id, p.sku, p.nombre, p.categoria, i.stock, i.stock_minimo
        FROM productos p JOIN inventario i ON p.id = i.producto_id
        WHERE p.activo = 1
    """).fetchall()
    ranked = sorted(
        [(max(_similarity(product_name, row["nombre"]),
              _similarity(product_name, row["sku"])), dict(row)) for row in rows],
        key=lambda pair: pair[0], reverse=True,
    )
    if not ranked or ranked[0][0] < 0.78:
        return None
    # Never silently choose between equally plausible catalog entries.
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.04:
        return None
    return ranked[0][1]


def reserve_inventory(order_products: list[dict], conn) -> list[str]:
    """Validate the aggregate and reserve inside the caller's transaction."""
    errors, totals, products = [], {}, {}
    for item in order_products:
        name, quantity = item.get("nombre"), item.get("cantidad")
        if (not isinstance(quantity, (int, float)) or isinstance(quantity, bool)
                or not math.isfinite(quantity) or quantity <= 0 or quantity % 1):
            errors.append(f"Cantidad inválida para {name}: debe ser un entero positivo.")
            continue
        product = find_product_by_name(name or "", conn)
        if not product:
            errors.append(f"Producto no registrado o ambiguo: {name}")
            continue
        pid = product["id"]
        products[pid] = product
        totals[pid] = totals.get(pid, 0) + int(quantity)
    for pid, requested in totals.items():
        product = products[pid]
        if requested > product["stock"]:
            errors.append(f"Stock insuficiente para {product['nombre']}. "
                          f"Solicitado: {requested}. Disponible: {product['stock']}.")
    if errors:
        return errors
    for pid, requested in totals.items():
        result = conn.execute(
            "UPDATE inventario SET stock=stock-? WHERE producto_id=? AND stock>=?",
            (requested, pid, requested),
        )
        if result.rowcount != 1:
            raise RuntimeError("Inventory changed during reservation")
    return []


def list_inventory() -> list[dict]:
    with closing(get_connection()) as conn:
        rows = conn.execute("""
            SELECT p.id, p.sku, p.nombre, p.categoria, i.stock, i.stock_minimo
            FROM inventario i JOIN productos p ON p.id = i.producto_id
            WHERE p.activo = 1 ORDER BY p.categoria, p.nombre
        """)
        return [dict(row) | {"stock_bajo": row["stock"] <= row["stock_minimo"]}
                for row in rows]
