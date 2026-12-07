import io
import os
import sys
import time
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "mysql+pymysql://campus_user:campus_dev_password@localhost/campus_marketplace")
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-only-secret")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import jwt
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from PIL import Image
from pydantic import ValidationError

from app.core.dependencies import get_optional_user_id
from app.core.security import create_access_token, decode_access_token
from app.main import MAX_IMAGE_BYTES, decode_listing_image
from app.schemas.auth import RegisterRequest
from app.schemas.listings import ListingUpdate
from app.services.recommendations import recommend_listings
from app.services.reservations import expire_pending_reservations


def png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), color=(40, 90, 140)).save(buffer, format="PNG")
    return buffer.getvalue()


class SchemaUnitTests(unittest.TestCase):
    def test_register_accepts_buyer_and_seller_roles(self):
        for role in ("buyer", "seller"):
            request = RegisterRequest(
                email="student@slu.edu", password="passphrase-123", name="Student", role=role,
            )
            self.assertEqual(request.role, role)

    def test_register_rejects_unknown_role(self):
        with self.assertRaises(ValidationError):
            RegisterRequest(email="student@slu.edu", password="passphrase-123", name="Student", role="admin")

    def test_listing_patch_requires_at_least_one_non_null_field(self):
        with self.assertRaises(ValidationError):
            ListingUpdate()
        with self.assertRaises(ValidationError):
            ListingUpdate(title=None)
        self.assertEqual(ListingUpdate(title="Updated title").title, "Updated title")

class AuthenticationUnitTests(unittest.TestCase):
    def test_optional_user_is_anonymous_without_credentials(self):
        self.assertIsNone(get_optional_user_id(None))

    def test_optional_user_reads_token_subject(self):
        token = create_access_token(42)
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        self.assertEqual(get_optional_user_id(credentials), 42)

    def test_optional_user_rejects_expired_token(self):
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="expired.token.value")
        with patch("app.core.dependencies.decode_access_token", side_effect=jwt.ExpiredSignatureError):
            with self.assertRaises(HTTPException) as error:
                get_optional_user_id(credentials)
        self.assertEqual(error.exception.status_code, 401)

    def test_security_decoder_rejects_expired_signed_token(self):
        now = int(time.time())
        token = jwt.encode({"sub": "42", "iat": now - 120, "exp": now - 60},
                           os.environ["JWT_SECRET_KEY"], algorithm="HS256")
        with self.assertRaises(jwt.ExpiredSignatureError):
            decode_access_token(token)


class ImageValidationUnitTests(unittest.TestCase):
    def test_valid_png_is_decoded(self):
        image, image_format = decode_listing_image(png_bytes())
        self.assertEqual(image_format, "PNG")
        self.assertEqual(image.size, (2, 2))

    def test_invalid_file_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            decode_listing_image(b"not an image")
        self.assertEqual(error.exception.status_code, 415)

    def test_unsupported_image_format_is_rejected(self):
        buffer = io.BytesIO()
        Image.new("RGB", (2, 2)).save(buffer, format="GIF")
        with self.assertRaises(HTTPException) as error:
            decode_listing_image(buffer.getvalue())
        self.assertEqual(error.exception.status_code, 415)

    def test_image_size_limit_is_enforced_before_decode(self):
        with self.assertRaises(HTTPException) as error:
            decode_listing_image(b"x" * (MAX_IMAGE_BYTES + 1))
        self.assertEqual(error.exception.status_code, 413)


class ServiceUnitTests(unittest.TestCase):
    def test_expiry_restores_one_unit_per_pending_reservation(self):
        connection = MagicMock()
        connection.execute.side_effect = [
            _MappingResult([
                {"id": 10, "listing_id": 50},
                {"id": 11, "listing_id": 50},
            ]),
            _RowCount(1), _RowCount(1), _RowCount(1), _RowCount(1),
        ]
        transaction = MagicMock()
        transaction.__enter__.return_value = connection
        with patch("app.services.reservations.engine.begin", return_value=transaction):
            count = expire_pending_reservations()

        self.assertEqual(count, 2)
        listing_updates = [str(call.args[0]) for call in connection.execute.call_args_list
                           if "UPDATE listings" in str(call.args[0])]
        self.assertEqual(len(listing_updates), 2)

    def test_expiry_does_not_restock_if_reservation_was_already_processed(self):
        connection = MagicMock()
        connection.execute.side_effect = [
            _MappingResult([{"id": 12, "listing_id": 51}]),
            _RowCount(0),
        ]
        transaction = MagicMock()
        transaction.__enter__.return_value = connection
        with patch("app.services.reservations.engine.begin", return_value=transaction):
            count = expire_pending_reservations()
        self.assertEqual(count, 0)
        self.assertFalse(any("UPDATE listings" in str(call.args[0])
                             for call in connection.execute.call_args_list))

    def test_recommendations_rank_textually_similar_items_first(self):
        history = [{"title": "Calculus textbook", "description": "Math calculus textbook for study"}]
        candidates = [
            _candidate(1, "Desk chair", "Dorm furniture for a room"),
            _candidate(2, "Calculus study guide", "Math textbook and calculus review"),
        ]
        connection = _FakeConnection([_MappingResult(history), _MappingResult(candidates)])
        database = MagicMock()
        database.__enter__.return_value = connection
        with patch("app.services.recommendations.engine.connect", return_value=database):
            results = recommend_listings(99)
        self.assertEqual(results[0]["title"], "Calculus study guide")
        self.assertGreater(results[0]["recommendation_score"], results[1]["recommendation_score"])

    def test_recommendations_use_recent_items_for_cold_start(self):
        candidates = [_candidate(2, "Newer listing", "Recently added item"),
                      _candidate(1, "Older listing", "Earlier item")]
        connection = _FakeConnection([_MappingResult([]), _MappingResult(candidates)])
        database = MagicMock()
        database.__enter__.return_value = connection
        with patch("app.services.recommendations.engine.connect", return_value=database):
            results = recommend_listings(99)
        self.assertEqual(results[0]["recommendation_reason"], "recent")
        self.assertEqual(results[0]["title"], "Newer listing")


class _MappingResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class _RowCount:
    def __init__(self, rowcount):
        self.rowcount = rowcount


class _FakeConnection:
    def __init__(self, results):
        self.results = iter(results)

    def execute(self, *_args, **_kwargs):
        return next(self.results)


def _candidate(listing_id, title, description):
    return {
        "id": listing_id, "title": title, "description": description,
        "image_url": None, "item_condition": "Good", "price": 10.0,
        "quantity": 1, "category_id": 1, "category_name": "Textbooks",
        "seller_id": 2, "seller_name": "Seller", "created_at": None,
    }


if __name__ == "__main__":
    unittest.main()
