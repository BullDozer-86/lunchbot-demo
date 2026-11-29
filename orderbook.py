"""Business-lunch order core (sanitized excerpt of a production MAX bot).

Rules encoded here come from the real cafe workflow:
  * lunch orders are accepted Mon-Fri only;
  * cutoff is 11:30 local time (cafe timezone UTC+5);
  * a guest may cancel until the order is marked COOKING;
  * every money field is integer kopecks, never float.
Storage is SQLite so the demo runs with the standard library only.
"""
from __future__ import annotations

import os
import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

CAFE_TZ = timezone(timedelta(hours=5))  # Ekaterinburg, cafe local time
CUTOFF = time(11, 30)
WEEKEND = {5, 6}  # Sat, Sun

MENU = {
    "lunch-1": {"title": "Суп + котлета + гарнир + компот", "price": 45000},
    "lunch-2": {"title": "Салат + рыба + рис + морс", "price": 45000},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    lunch_id TEXT NOT NULL,
    guest TEXT NOT NULL,
    phone TEXT,
    pickup_at TEXT,
    status TEXT NOT NULL,
    price INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""


class OrderError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Order:
    id: str
    lunch_id: str
    guest: str
    status: str
    price: int
    pickup_at: str | None
    created_at: str

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "lunchId": self.lunch_id,
            "guest": self.guest,
            "status": self.status,
            "price": self.price,
            "pickupAt": self.pickup_at,
            "createdAt": self.created_at,
        }


def _row_to_order(row: sqlite3.Row) -> Order:
    return Order(
        id=row["id"],
        lunch_id=row["lunch_id"],
        guest=row["guest"],
        status=row["status"],
        price=row["price"],
        pickup_at=row["pickup_at"],
        created_at=row["created_at"],
    )


class OrderBook:
    def __init__(self, path: str = ":memory:"):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def create(self, lunch_id: str, guest: str, now: datetime | None = None,
               phone: str | None = None) -> Order:
        now = (now or datetime.now(CAFE_TZ)).astimezone(CAFE_TZ)
        if lunch_id not in MENU:
            raise OrderError("unknown_lunch", f"нет такого ланча: {lunch_id}")
        if not guest.strip():
            raise OrderError("empty_guest", "имя гостя обязательно")
        if now.weekday() in WEEKEND:
            raise OrderError("weekend", "в выходные ланчи не готовим")
        if now.time() > CUTOFF:
            raise OrderError("after_cutoff", "заказ на сегодня уже закрыт (cutoff 11:30)")

        order = Order(
            id=str(uuid.uuid4()),
            lunch_id=lunch_id,
            guest=guest.strip(),
            status="NEW",
            price=int(MENU[lunch_id]["price"]),
            pickup_at=now.replace(hour=13, minute=0, second=0, microsecond=0).isoformat(),
            created_at=now.isoformat(),
        )
        self.conn.execute(
            "INSERT INTO orders (id, lunch_id, guest, phone, pickup_at, status, price, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (order.id, order.lunch_id, order.guest, phone, order.pickup_at,
             order.status, order.price, order.created_at),
        )
        self.conn.commit()
        return order

    def get(self, order_id: str) -> Order:
        row = self.conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            raise OrderError("not_found", "заказ не найден")
        return _row_to_order(row)

    def cancel(self, order_id: str) -> Order:
        order = self.get(order_id)
        if order.status in {"COOKING", "DONE", "CANCELLED"}:
            raise OrderError("not_cancellable", f"заказ в статусе {order.status}")
        self.conn.execute("UPDATE orders SET status = 'CANCELLED' WHERE id = ?", (order.id,))
        self.conn.commit()
        return self.get(order_id)

    def advance(self, order_id: str) -> Order:
        """NEW -> COOKING -> DONE."""
        order = self.get(order_id)
        nxt = {"NEW": "COOKING", "COOKING": "DONE"}.get(order.status)
        if nxt is None:
            raise OrderError("not_advanceable", f"заказ в статусе {order.status}")
        self.conn.execute("UPDATE orders SET status = ? WHERE id = ?", (nxt, order.id))
        self.conn.commit()
        return self.get(order_id)


def parse_intent(text: str) -> dict | None:
    """Very small MAX-message parser: 'ланч 1 на Ивана' -> {'lunchId': 'lunch-1', 'guest': 'Ивана'}."""
    m = re.search(r"ланч\s*№?\s*(\d+)", (text or "").lower())
    if m is None or f"lunch-{m.group(1)}" not in MENU:
        return None
    rest = re.sub(r"ланч\s*№?\s*\d+", " ", text or "", flags=re.IGNORECASE)
    guest = re.sub(r"\s+", " ", rest).strip()
    guest = re.sub(r"^на\s+", "", guest, flags=re.IGNORECASE).strip()
    return {"lunchId": f"lunch-{m.group(1)}", "guest": guest or "гость"}


def main() -> None:  # tiny smoke run: python3 orderbook.py
    book = OrderBook(os.environ.get("LUNCH_DB", ":memory:"))
    order = book.create("lunch-1", "Иван")
    print(order.as_dict())
    print(book.advance(order.id).status)


if __name__ == "__main__":
    main()