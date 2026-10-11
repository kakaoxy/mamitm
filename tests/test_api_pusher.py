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


class TestApiPusherFailedRecords(unittest.TestCase):
    """验证 PushResult.failed_records 在失败/部分失败时被正确回填，供上层重试"""

    @patch.object(ApiPusher, '_make_request_with_retry')
    def test_partial_failure_returns_failed_records(self, mock_retry):
        """HTTP 200 但服务端报告部分失败：failed_records 应按 index 回填"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "total": 3, "success": 1, "failed": 2,
            "errors": [
                {"index": 0, "source_property_id": "1", "reason": "数据无效"},
                {"index": 2, "source_property_id": "3", "reason": "重复数据"},
            ],
        }
        mock_retry.return_value = mock_response

        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="test-key")
        records = [{"房源ID": "1"}, {"房源ID": "2"}, {"房源ID": "3"}]
        result = pusher.push_batch(records)

        self.assertEqual(result.failed, 2)
        self.assertEqual(len(result.failed_records), 2)
        # failed_records 应该是 index=0 和 index=2 对应的原始记录
        self.assertEqual(result.failed_records[0]["房源ID"], "1")
        self.assertEqual(result.failed_records[1]["房源ID"], "3")

    @patch.object(ApiPusher, '_make_request_with_retry')
    def test_server_error_returns_all_failed_records(self, mock_retry):
        """HTTP 500 整批失败：failed_records 应包含全部原始记录"""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.json.return_value = {"detail": "服务器内部错误"}
        mock_response.text = '{"detail":"服务器内部错误"}'
        mock_retry.return_value = mock_response

        pusher = ApiPusher(api_url="http://localhost:8000/api", api_key="test-key")
        records = [{"房源ID": str(i)} for i in range(5)]
        result = pusher.push_batch(records)

        self.assertEqual(result.failed, 5)
        self.assertEqual(len(result.failed_records), 5)
        # 验证引用是原始记录（同一对象）
        for original, failed in zip(records, result.failed_records):
            self.assertIs(original, failed)


if __name__ == "__main__":
    unittest.main()
