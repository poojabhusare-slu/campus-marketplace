import asyncio
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "mysql+pymysql://campus_user:campus_dev_password@localhost/campus_marketplace",
)
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-only-secret")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.main import AI_DESCRIPTION_TIMEOUT_SECONDS, app, describe_listing
from app.core.dependencies import get_current_user_id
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

    def test_provider_timeout_returns_fallback_within_three_seconds(self):
        async def delayed_response(**_kwargs):
            await asyncio.sleep(AI_DESCRIPTION_TIMEOUT_SECONDS + 0.1)

        with patch.dict(os.environ, {"OPENAI_API_KEY": "valid-test-key"}), patch(
            "openai.AsyncOpenAI"
        ) as client_factory, self.assertLogs("campus_marketplace", level="WARNING") as logs:
            client_factory.return_value.responses.create = AsyncMock(side_effect=delayed_response)
            started_at = time.perf_counter()
            result = asyncio.run(describe_listing(self.request(), seller_id=9))
            elapsed = time.perf_counter() - started_at

        self.assertTrue(result["used_fallback"])
        self.assertTrue(result["description"].strip())
        self.assertLess(elapsed, 3.0)
        self.assertIn("reason=TimeoutError", " ".join(logs.output))

    def test_timeout_through_http_route_returns_200_with_fallback(self):
        async def delayed_response(**_kwargs):
            await asyncio.sleep(0.1)

        with patch.dict(os.environ, {"OPENAI_API_KEY": "valid-test-key"}), patch(
            "app.main.AI_DESCRIPTION_TIMEOUT_SECONDS", 0.01
        ), patch("openai.AsyncOpenAI") as client_factory:
            client_factory.return_value.responses.create = AsyncMock(
                side_effect=delayed_response
            )
            app.dependency_overrides[get_current_user_id] = lambda: 9
            try:
                response = TestClient(app).post(
                    "/listings/describe",
                    json={
                        "title": "Desk lamp",
                        "category": "Furniture",
                        "condition": "Good",
                    },
                )
            finally:
                app.dependency_overrides.pop(get_current_user_id, None)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["description"].strip())
        self.assertTrue(body["used_fallback"])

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
