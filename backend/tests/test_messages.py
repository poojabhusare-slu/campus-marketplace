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

from app.main import create_message, get_message_thread
from app.schemas.messages import MessageCreate


class MessageTests(unittest.TestCase):
    def test_buyer_can_message_listing_seller(self):
        row = {
            "message_id": 55,
            "listing_id": 7,
            "sender_id": 1,
            "recipient_id": 2,
            "body": "Is pickup available today?",
            "sent_at": None,
            "read_at": None,
        }
        connection, database = self._transaction([
            self._user_result({"email": "buyer@example.com", "role": "buyer"}),
            self._user_result({"seller_id": 2, "status": "active"}),
            self._user_result({"id": 2, "role": "seller"}),
            MagicMock(lastrowid=55),
            self._message_result(row),
        ])
        with patch("app.main.engine.begin", return_value=database):
            result = create_message(
                MessageCreate(listing_id=7, recipient_id=2, body=" Is pickup available today? "),
                sender_id=1,
            )

        self.assertEqual(result, row)
        self.assertEqual(connection.execute.call_args_list[3].args[1]["body"], "Is pickup available today?")

    def test_buyer_cannot_message_a_different_seller(self):
        connection, database = self._transaction([
            self._user_result({"email": "buyer@example.com", "role": "buyer"}),
            self._user_result({"seller_id": 2, "status": "active"}),
            self._user_result({"id": 3, "role": "seller"}),
        ])
        with patch("app.main.engine.begin", return_value=database):
            with self.assertRaises(HTTPException) as error:
                create_message(MessageCreate(listing_id=7, recipient_id=3, body="Hello"), sender_id=1)

        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(connection.execute.call_count, 3)

    def test_seller_cannot_start_unrelated_buyer_conversation(self):
        relationship = MagicMock()
        relationship.scalar_one.return_value = 0
        connection, database = self._transaction([
            self._user_result({"email": "seller@example.com", "role": "seller"}),
            self._user_result({"seller_id": 1, "status": "active"}),
            self._user_result({"id": 3, "role": "buyer"}),
            relationship,
        ])
        with patch("app.main.engine.begin", return_value=database):
            with self.assertRaises(HTTPException) as error:
                create_message(MessageCreate(listing_id=7, recipient_id=3, body="Hello"), sender_id=1)

        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(connection.execute.call_count, 4)

    def test_reading_thread_marks_incoming_messages_as_read(self):
        history = [{"message_id": 9, "sender_id": 2, "body": "Yes, that works."}]
        connection, database = self._transaction([
            MagicMock(scalar_one_or_none=MagicMock(return_value=1)),
            MagicMock(),
            self._message_rows_result(history),
        ])
        with patch("app.main.engine.begin", return_value=database):
            result = get_message_thread(listing_id=7, peer_user_id=2, user_id=1)

        self.assertEqual(result["items"], history)
        self.assertEqual(connection.execute.call_count, 3)
        self.assertEqual(connection.execute.call_args_list[1].args[1], {
            "listing_id": 7,
            "user_id": 1,
            "peer_user_id": 2,
        })

    @staticmethod
    def _user_result(value):
        result = MagicMock()
        result.mappings.return_value.one_or_none.return_value = value
        return result

    @staticmethod
    def _message_result(value):
        result = MagicMock()
        result.mappings.return_value.one.return_value = value
        return result

    @staticmethod
    def _message_rows_result(value):
        result = MagicMock()
        result.mappings.return_value.all.return_value = value
        return result

    @staticmethod
    def _transaction(results):
        connection = MagicMock()
        connection.execute.side_effect = results
        database = MagicMock()
        database.__enter__.return_value = connection
        return connection, database


if __name__ == "__main__":
    unittest.main()
