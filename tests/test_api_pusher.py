import sys
import os
import unittest
from unittest.mock import patch, MagicMock

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pusher.api_pusher import ApiPusher
from pusher.push_result import PushResult


class TestApiPusherPushBatchEmptyRecords(unittest.TestCase):

    def test_push_batch_empty_records(self):
        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="test-key")
        result = pusher.push_batch([])
        self.assertEqual(result.total, 0)
        self.assertEqual(result.success, 0)
        self.assertEqual(result.failed, 0)
        self.assertEqual(result.errors, [])


class TestApiPusherNoApiKey(unittest.TestCase):

    def test_push_batch_no_api_key(self):
        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="")
        records = [{"房源ID": "1"}, {"房源ID": "2"}]
        result = pusher.push_batch(records)
        self.assertEqual(result.total, 2)
        self.assertEqual(result.success, 0)
        self.assertEqual(result.failed, 2)
        self.assertEqual(len(result.errors), 2)


class TestApiPusherAuthError(unittest.TestCase):

    @patch.object(ApiPusher, '_make_request_with_retry')
    def test_push_batch_auth_error_401(self, mock_retry):
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.json.return_value = {"detail": "Invalid API key"}
        mock_response.text = "Unauthorized"
        mock_retry.return_value = mock_response

        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="bad-key")
        records = [{"房源ID": "1"}]
        result = pusher.push_batch(records)
        self.assertEqual(result.failed, 1)
        self.assertEqual(result.success, 0)

    @patch.object(ApiPusher, '_make_request_with_retry')
    def test_push_batch_auth_error_403(self, mock_retry):
        mock_response = MagicMock()
        mock_response.status_code = 403
        mock_response.json.return_value = {"detail": "Forbidden"}
        mock_response.text = "Forbidden"
        mock_retry.return_value = mock_response

        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="bad-key")
        records = [{"房源ID": "1"}]
        result = pusher.push_batch(records)
        self.assertEqual(result.failed, 1)
        self.assertEqual(result.success, 0)


class TestApiPusherTimeout(unittest.TestCase):

    @patch.object(ApiPusher, '_make_request_with_retry')
    def test_push_batch_timeout(self, mock_retry):
        import requests
        mock_retry.side_effect = requests.exceptions.Timeout("Connection timed out")

        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="test-key")
        records = [{"房源ID": "1"}]
        result = pusher.push_batch(records)
        self.assertEqual(result.failed, 1)
        self.assertEqual(result.success, 0)


class TestApiPusherConnectionError(unittest.TestCase):

    @patch.object(ApiPusher, '_make_request_with_retry')
    def test_push_batch_connection_error(self, mock_retry):
        import requests
        mock_retry.side_effect = requests.exceptions.ConnectionError("Connection refused")

        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="test-key")
        records = [{"房源ID": "1"}]
        result = pusher.push_batch(records)
        self.assertEqual(result.failed, 1)
        self.assertEqual(result.success, 0)


class TestApiPusherSuccess(unittest.TestCase):

    @patch.object(ApiPusher, '_make_request_with_retry')
    def test_push_batch_success(self, mock_retry):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"total": 2, "success": 2, "failed": 0, "errors": []}
        mock_retry.return_value = mock_response

        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="test-key")
        records = [{"房源ID": "1"}, {"房源ID": "2"}]
        result = pusher.push_batch(records)
        self.assertEqual(result.total, 2)
        self.assertEqual(result.success, 2)
        self.assertEqual(result.failed, 0)


if __name__ == "__main__":
    unittest.main()
