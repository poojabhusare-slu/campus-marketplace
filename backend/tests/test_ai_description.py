import asyncio
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault(
    "DATABASE_URL",
    "mysql+pymysql://campus_user:campus_dev_password@localhost/campus_marketplace",
)
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-only-secret")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.main import app, describe_listing
from app.schemas.listings import DescribeRequest


class AiDescriptionTests(unittest.TestCase):
    def setUp(self):
        connection = MagicMock()
        result = MagicMock()
        result.mappings.return_value.one_or_none.return_value = {
            "email": "seller@slu.edu",
            "role": "seller",
        }
        connection.execute.return_value = result
        database = MagicMock()
        database.__enter__.return_value = connection
        self.database_connection = patch(
            "app.main.engine.connect", return_value=database
        )
        self.database_connection.start()
        self.addCleanup(self.database_connection.stop)

    def request(self):
        return DescribeRequest(
            title="Desk lamp", category="Furniture", item_condition="Good"
        )

    def test_missing_api_key_returns_fallback_and_logs_model_skipped(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), self.assertLogs(
            "campus_marketplace", level="INFO"
        ) as logs:
            result = asyncio.run(describe_listing(self.request(), seller_id=9))

        self.assertTrue(result["used_fallback"])
        self.assertIn("AI model skipped", " ".join(logs.output))
        self.assertIn("reason=missing_api_key", " ".join(logs.output))

    def test_invalid_api_key_failure_returns_fallback_and_logs_reason(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "invalid-test-key"}), patch(
            "openai.AsyncOpenAI"
        ) as client_factory, self.assertLogs("campus_marketplace", level="WARNING") as logs:
            client_factory.return_value.responses.create = AsyncMock(
                side_effect=RuntimeError("simulated unauthorized response")
            )
            result = asyncio.run(describe_listing(self.request(), seller_id=9))

        self.assertTrue(result["used_fallback"])
        self.assertIn("AI model not used", " ".join(logs.output))
        self.assertIn("reason=RuntimeError", " ".join(logs.output))

    def test_successful_model_response_is_returned_and_logged(self):
        with patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "valid-test-key", "OPENAI_MODEL": "test-model"},
        ), patch("openai.AsyncOpenAI") as client_factory, self.assertLogs(
            "campus_marketplace", level="INFO"
        ) as logs:
            client_factory.return_value.responses.create = AsyncMock(
                return_value=SimpleNamespace(output_text="A working desk lamp.")
            )
            result = asyncio.run(describe_listing(self.request(), seller_id=9))

        self.assertEqual(result["description"], "A working desk lamp.")
        self.assertFalse(result["used_fallback"])
        self.assertIn("AI model used successfully", " ".join(logs.output))
        self.assertIn("model=test-model", " ".join(logs.output))

    def test_static_description_route_is_registered_before_listing_id_route(self):
        paths = [route.path for route in app.routes]
        self.assertLess(paths.index("/listings/describe"), paths.index("/listings/{listing_id}"))


if __name__ == "__main__":
    unittest.main()
