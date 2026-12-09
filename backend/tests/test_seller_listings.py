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

from app.main import list_seller_listings


class SellerListingsTests(unittest.TestCase):
    def test_buyer_cannot_read_seller_listing_dashboard(self):
        connection, database = self._database_for_user({"email": "buyer@example.com", "role": "buyer"})
        with patch("app.main.engine.connect", return_value=database):
            with self.assertRaises(HTTPException) as error:
                list_seller_listings(limit=20, offset=0, seller_id=8)

        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(connection.execute.call_count, 1)

    def test_dashboard_returns_only_authenticated_sellers_listings(self):
        listing = {
            "id": 22,
            "title": "Desk lamp",
            "description": "Working lamp",
            "image_url": None,
            "item_condition": "Good",
            "price": 12.5,
            "quantity": 1,
            "category_id": 2,
            "category_name": "Other",
            "status": "active",
            "created_at": None,
        }
        connection, database = self._database_for_user(
            {"email": "seller@example.com", "role": "seller"}, [listing]
        )
        with patch("app.main.engine.connect", return_value=database):
            result = list_seller_listings(limit=20, offset=0, seller_id=12)

        self.assertEqual(result["items"], [listing])
        self.assertEqual(result["has_more"], False)
        query_params = connection.execute.call_args_list[1].args[1]
        self.assertEqual(query_params["seller_id"], 12)

    def test_dashboard_paginates_with_has_more_flag(self):
        listings = [{"id": 1}, {"id": 2}]
        _, database = self._database_for_user(
            {"email": "seller@example.com", "role": "seller"}, listings
        )
        with patch("app.main.engine.connect", return_value=database):
            result = list_seller_listings(limit=1, offset=0, seller_id=12)

        self.assertEqual(result["items"], [{"id": 1}])
        self.assertTrue(result["has_more"])

    @staticmethod
    def _database_for_user(user, listings=None):
        connection = MagicMock()
        user_result = MagicMock()
        user_result.mappings.return_value.one_or_none.return_value = user
        listing_result = MagicMock()
        listing_result.mappings.return_value.all.return_value = listings or []
        connection.execute.side_effect = [user_result, listing_result]
        database = MagicMock()
        database.__enter__.return_value = connection
        return connection, database


if __name__ == "__main__":
    unittest.main()
