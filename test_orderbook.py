import json
import unittest
from datetime import datetime, timedelta, timezone

from orderbook import CAFE_TZ, OrderBook, OrderError, parse_intent

MONDAY_9AM = datetime(2026, 11, 30, 9, 0, tzinfo=CAFE_TZ)   # Mon, before cutoff
MONDAY_NOON = datetime(2026, 11, 30, 12, 0, tzinfo=CAFE_TZ)  # Mon, after cutoff
SATURDAY = datetime(2026, 12, 5, 9, 0, tzinfo=CAFE_TZ)


class OrderBookTest(unittest.TestCase):
    def setUp(self):
        self.book = OrderBook()

    def tearDown(self):
        self.book.close()

    def test_create_sets_price_and_pickup(self):
        order = self.book.create("lunch-1", "  Иван  ", now=MONDAY_9AM)
        self.assertEqual(order.guest, "Иван")
        self.assertEqual(order.status, "NEW")
        self.assertEqual(order.price, 45000)          # integer kopecks, not float
        self.assertTrue(order.pickup_at.endswith("+05:00"))
        self.assertEqual(order.created_at, MONDAY_9AM.isoformat())

    def test_weekend_rejected(self):
        with self.assertRaises(OrderError) as ctx:
            self.book.create("lunch-1", "Иван", now=SATURDAY)
        self.assertEqual(ctx.exception.code, "weekend")

    def test_after_cutoff_rejected(self):
        with self.assertRaises(OrderError) as ctx:
            self.book.create("lunch-2", "Иван", now=MONDAY_NOON)
        self.assertEqual(ctx.exception.code, "after_cutoff")

    def test_unknown_lunch_and_empty_guest(self):
        with self.assertRaises(OrderError) as ctx:
            self.book.create("lunch-9", "Иван", now=MONDAY_9AM)
        self.assertEqual(ctx.exception.code, "unknown_lunch")
        with self.assertRaises(OrderError) as ctx:
            self.book.create("lunch-1", "   ", now=MONDAY_9AM)
        self.assertEqual(ctx.exception.code, "empty_guest")

    def test_cancel_then_not_cancellable_once_cooking(self):
        order = self.book.create("lunch-1", "Иван", now=MONDAY_9AM)
        self.assertEqual(self.book.cancel(order.id).status, "CANCELLED")
        with self.assertRaises(OrderError):
            self.book.cancel(order.id)

        other = self.book.create("lunch-2", "Пётр", now=MONDAY_9AM)
        self.book.advance(other.id)  # -> COOKING
        with self.assertRaises(OrderError) as ctx:
            self.book.cancel(other.id)
        self.assertEqual(ctx.exception.code, "not_cancellable")

    def test_parse_intent(self):
        self.assertEqual(parse_intent("ланч 2 на Марью"),
                         {"lunchId": "lunch-2", "guest": "Марью"})
        self.assertIsNone(parse_intent("привет"))


if __name__ == "__main__":
    unittest.main(verbosity=2)