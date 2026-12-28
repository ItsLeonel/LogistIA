"""Initialize schema; opt in to synthetic inventory and Telegram demo users."""
import argparse
from contextlib import closing
from app.core.database import init_db, get_connection

CATALOG = [
    ("LAP-LEN", "Laptop Lenovo", "Computación", 20, 4),
    ("MON-SAM", "Monitor Samsung", "Computación", 15, 4),
    ("TEC-LOG", "Teclado Logitech", "Periféricos", 50, 10),
    ("MOU-LOG", "Mouse Logitech", "Periféricos", 50, 10),
    ("IMP-HP", "Impresora HP", "Oficina", 8, 2),
    ("ROU-TP", "Router TP Link", "Redes", 10, 2),
    ("CAB-HD", "Cable HDMI", "Accesorios", 3, 5),
]


def seed_demo():
    with closing(get_connection()) as conn, conn:
        for sku, name, category, stock, minimum in CATALOG:
            conn.execute("INSERT OR IGNORE INTO productos(sku,nombre,categoria) VALUES(?,?,?)",
                         (sku, name, category))
            conn.execute("INSERT OR IGNORE INTO inventario(producto_id,stock,stock_minimo) "
                         "SELECT id,?,? FROM productos WHERE sku=?", (stock, minimum, sku))


def register_user(telegram_id, role, name, zone=None):
    with closing(get_connection()) as conn, conn:
        conn.execute("INSERT INTO usuarios(telegram_id,nombre,rol,zona) VALUES(?,?,?,?) "
                     "ON CONFLICT(telegram_id) DO UPDATE SET nombre=excluded.nombre,"
                     "rol=excluded.rol,zona=excluded.zona,activo=1",
                     (telegram_id, name, role, zone))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--telegram-id")
    parser.add_argument("--role", choices=["cliente", "duenio", "bodega", "chofer"], default="cliente")
    parser.add_argument("--name", default="Cliente Demo")
    parser.add_argument("--zone", default="Cumbayá")
    args = parser.parse_args()
    init_db()
    if args.demo:
        seed_demo()
    if args.telegram_id:
        if not args.telegram_id.isdigit():
            parser.error("Telegram ID must be numeric")
        register_user(args.telegram_id, args.role, args.name, args.zone)
    print("LogistIA database initialized.")
