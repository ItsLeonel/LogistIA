import sqlite3
import json
import os
from contextlib import closing
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DB_PATH = Path(os.getenv("LOGISTIA_DB_PATH", str(BASE_DIR / "data" / "logistiai.db")))

def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)

    conn.row_factory = sqlite3.Row 

    conn.execute("PRAGMA foreign_keys = ON")

    return conn

def init_db() -> None:
    conn = get_connection()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE,
            nombre TEXT NOT NULL, categoria TEXT NOT NULL, activo INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS inventario (
            producto_id INTEGER PRIMARY KEY REFERENCES productos(id),
            stock INTEGER NOT NULL CHECK(stock >= 0),
            stock_minimo INTEGER NOT NULL CHECK(stock_minimo >= 0)
        );
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY, telegram_id TEXT NOT NULL UNIQUE,
            nombre TEXT NOT NULL, rol TEXT NOT NULL, activo INTEGER DEFAULT 1,
            zona TEXT, direccion TEXT, maps_url TEXT
        );
        CREATE TABLE IF NOT EXISTS automation_events (
            event_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
            response_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)
    # Tabla orders
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente TEXT,
        telefono TEXT,
        zona TEXT,
        direccion TEXT,
        urgencia TEXT,
        hora_limite TEXT,
        observaciones TEXT,
        estado TEXT,
        score_prioridad INTEGER DEFAULT 100,
        errores TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Tabla productos del pedido
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS order_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    nombre TEXT,
    cantidad REAL,
    unidad TEXT,
    FOREIGN KEY(order_id) REFERENCES orders(id)
)
    """)

    # Tabla zonas
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS zones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL UNIQUE,
        latitud REAL,
        longitud REAL,
        tipo TEXT,
        activo INTEGER DEFAULT 1
    )
    """)

    # Tabla logs
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event TEXT NOT NULL,
        detail TEXT NOT NULL,
        level TEXT DEFAULT 'INFO',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

        # Verificar si ya existen zonas
    cursor.execute("SELECT COUNT(*) as total FROM zones")
    total = cursor.fetchone()["total"]

    if total == 0:

        zonas = [
            ("El Girón", None, None, "bodega", 1),
            ("La Magdalena", None, None, "sector", 1),
            ("El Condado", None, None, "sector", 1),
            ("La Carolina", None, None, "sector", 1),
            ("Centro Histórico", None, None, "sector", 1),
            ("Cumbayá", None, None, "sector", 1),
            ("Tumbaco", None, None, "sector", 1),
            ("Calderón", None, None, "sector", 1),
            ("Carapungo", None, None, "sector", 1),
            ("Valle de los Chillos", None, None, "sector", 1),
            ("Sur", None, None, "sector", 1),
            ("Norte", None, None, "sector", 1),
            ("Centro", None, None, "sector", 1),
        ]

        cursor.executemany("""
            INSERT INTO zones (
                nombre,
                latitud,
                longitud,
                tipo,
                activo
            )
            VALUES (?, ?, ?, ?, ?)
        """, zonas)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(estado)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_order_products_order ON order_products(order_id)")
    conn.commit()
    conn.close()


def save_order(order: dict, connection=None) -> dict:

    if connection is None:
        with closing(get_connection()) as conn, conn:
            return save_order(order, conn)
    conn = connection
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO orders (
            cliente,
            telefono,
            zona,
            direccion,
            urgencia,
            hora_limite,
            observaciones,
            estado,
            score_prioridad,
            errores
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        order.get("cliente"),
        order.get("telefono"),
        order.get("zona"),
        order.get("direccion"),
        order.get("urgencia"),
        order.get("hora_limite"),
        order.get("observaciones"),
        order.get("estado", "recibido"),
        order.get("score_prioridad", 100),
        json.dumps(order.get("errores"))
    ))

    order_id = cursor.lastrowid

    productos = order.get("productos", [])

    for producto in productos:
        cursor.execute("""
            INSERT INTO order_products (
                order_id,
                nombre,
                cantidad,
                unidad
            )
            VALUES (?, ?, ?, ?)
        """, (
            order_id,
            producto.get("nombre"),
            producto.get("cantidad"),
            producto.get("unidad")
        ))

    return {
        "id": order_id,
        "cliente": order.get("cliente"),
        "telefono": order.get("telefono"),
        "zona": order.get("zona"),
        "direccion": order.get("direccion"),
        "productos": productos,
        "urgencia": order.get("urgencia"),
        "hora_limite": order.get("hora_limite"),
        "observaciones": order.get("observaciones"),
        "estado": order.get("estado", "recibido"),
        "score_prioridad": order.get("score_prioridad", 100),
        "errores": order.get("errores")
    }
    
def parse_errors(value):
    if value is None:
        return None

    try:
        return json.loads(value)
    except Exception:
        return value

def get_all_orders() -> list[dict]:

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM orders
        ORDER BY id ASC
    """)

    rows = cursor.fetchall()

    orders = []

    for row in rows:

        cursor.execute("""
            SELECT nombre, cantidad, unidad
            FROM order_products
            WHERE order_id = ?
        """, (row["id"],))

        productos_rows = cursor.fetchall()

        productos = [
            {
                "nombre": producto["nombre"],
                "cantidad": producto["cantidad"],
                "unidad": producto["unidad"]
            }
            for producto in productos_rows
        ]

        order = {
            "id": row["id"],
            "cliente": row["cliente"],
            "telefono": row["telefono"],
            "zona": row["zona"],
            "direccion": row["direccion"],
            "productos": productos,
            "urgencia": row["urgencia"],
            "hora_limite": row["hora_limite"],
            "observaciones": row["observaciones"],
            "estado": row["estado"],
            "score_prioridad": row["score_prioridad"],
            "errores": parse_errors(row["errores"])
        }

        orders.append(order)

    conn.close()

    return orders

def get_status_summary() -> dict:

    conn = get_connection()
    cursor = conn.cursor()

    estados_oficiales = [
        "recibido",
        "pendiente_datos",
        "listo_para_despacho",
        "planificado",
        "en_ruta",
        "entregado",
        "cancelado"
    ]

    summary = {
        estado: 0
        for estado in estados_oficiales
    }

    cursor.execute("""
        SELECT estado, COUNT(*) as total
        FROM orders
        GROUP BY estado
    """)

    rows = cursor.fetchall()

    for row in rows:
        summary[row["estado"]] = row["total"]

    conn.close()

    return summary


def get_orders_by_status(status: str) -> list[dict]:

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE estado = ?
        ORDER BY id ASC
    """, (status,))

    rows = cursor.fetchall()

    orders = []

    for row in rows:

        cursor.execute("""
            SELECT nombre, cantidad, unidad
            FROM order_products
            WHERE order_id = ?
        """, (row["id"],))

        productos_rows = cursor.fetchall()

        productos = [
            {
                "nombre": producto["nombre"],
                "cantidad": producto["cantidad"],
                "unidad": producto["unidad"]
            }
            for producto in productos_rows
        ]

        order = {
            "id": row["id"],
            "cliente": row["cliente"],
            "telefono": row["telefono"],
            "zona": row["zona"],
            "direccion": row["direccion"],
            "productos": productos,
            "urgencia": row["urgencia"],
            "hora_limite": row["hora_limite"],
            "observaciones": row["observaciones"],
            "estado": row["estado"],
            "score_prioridad": row["score_prioridad"],
            "errores": parse_errors(row["errores"])
        }

        orders.append(order)

    conn.close()

    return orders


def update_order_status(
    order_id: int,
    status: str
) -> dict | None:

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE orders
        SET estado = ?
        WHERE id = ?
    """, (status, order_id))

    conn.commit()

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE id = ?
    """, (order_id,))

    row = cursor.fetchone()

    if row is None:
        conn.close()
        return None

    cursor.execute("""
        SELECT nombre, cantidad, unidad
        FROM order_products
        WHERE order_id = ?
    """, (order_id,))

    productos_rows = cursor.fetchall()

    productos = [
        {
            "nombre": producto["nombre"],
            "cantidad": producto["cantidad"],
            "unidad": producto["unidad"]
        }
        for producto in productos_rows
    ]

    order = {
        "id": row["id"],
        "cliente": row["cliente"],
        "telefono": row["telefono"],
        "zona": row["zona"],
        "direccion": row["direccion"],
        "productos": productos,
        "urgencia": row["urgencia"],
        "hora_limite": row["hora_limite"],
        "observaciones": row["observaciones"],
        "estado": row["estado"],
        "score_prioridad": row["score_prioridad"],
        "errores": parse_errors(row["errores"])
    }

    conn.close()

    return order


def save_log(
    event: str,
    detail: str
) -> None:

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO logs (
            event,
            detail,
            level
        )
        VALUES (?, ?, ?)
    """, (
        event,
        detail,
        "INFO"
    ))

    conn.commit()
    conn.close()
