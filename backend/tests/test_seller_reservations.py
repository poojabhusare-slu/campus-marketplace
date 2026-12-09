import os
import sys
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault(
    "DATABASE_URL",
    "mysql+pymysql://campus_user:campus_dev_password@localhost/campus_marketplace",
)
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-only-secret")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi import HTTPException

from app.main import list_seller_reservations


class SellerReservationTests(unittest.TestCase):
    def test_buyer_cannot_read_seller_reservations(self):
        connection = self._connection({"email": "buyer@example.com", "role": "buyer"})
        with patch("app.main.engine.connect", return_value=connection), patch(
            "app.main.expire_pending_reservations"
        ) as expire:
            with self.assertRaises(HTTPException) as error:
                list_seller_reservations(limit=50, offset=0, seller_id=8)

        self.assertEqual(error.exception.status_code, 403)
        expire.assert_not_called()

    def test_seller_results_are_scoped_to_authenticated_seller(self):
        rows = [{
            "reservation_id": 42,
            "listing_id": 5,
            "title": "Desk lamp",
            "buyer_email": "buyer@example.com",
            "status": "pending",
        } for _ in range(26)]
        seller_connection = self._connection({"email": "seller@example.com", "role": "seller"})
        reservations_connection = self._connection(rows=rows)
        with patch(
            "app.main.engine.connect", side_effect=[seller_connection, reservations_connection]
        ), patch("app.main.expire_pending_reservations") as expire:
            result = list_seller_reservations(limit=25, offset=10, seller_id=12)

        self.assertEqual(result["items"], rows[:25])
        self.assertEqual(result["limit"], 25)
        self.assertEqual(result["offset"], 10)
        self.assertTrue(result["has_more"])
        query_params = reservations_connection.__enter__.return_value.execute.call_args.args[1]
        self.assertEqual(query_params, {"seller_id": 12, "limit": 26, "offset": 10})
        expire.assert_called_once_with()

    @staticmethod
    def _connection(user=None, rows=None):
        connection = MagicMock()
        user_result = MagicMock()
        user_result.mappings.return_value.one_or_none.return_value = user
        rows_result = MagicMock()
        rows_result.mappings.return_value.all.return_value = rows or []
        connection.execute.side_effect = (
            [rows_result] if user is None and rows is not None else [user_result, rows_result]
        )
        context = MagicMock()
        context.__enter__.return_value = connection
        return context


if __name__ == "__main__":
    unittest.main()
