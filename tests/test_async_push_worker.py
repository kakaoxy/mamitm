import sys
import os
import unittest
import time
from unittest.mock import MagicMock, patch

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pusher.async_push_worker import AsyncPushWorker
from pusher.push_result import PushResult, PushError


class TestAsyncPushWorker(unittest.TestCase):

    def test_enqueue_and_shutdown(self):
        mock_service = MagicMock()
        worker = AsyncPushWorker(push_service=mock_service, max_queue_size=10)
        worker.start()

        records = [{"房源ID": "1"}, {"房源ID": "2"}]
        worker.enqueue(records)
        worker.shutdown(timeout=5.0)

        # 等待线程处理完成
        time.sleep(0.5)
        mock_service.push_records.assert_called_once_with(records)

    def test_queue_full_drops_data(self):
        mock_service = MagicMock()
        # 让 push_records 阻塞以保持队列满
        mock_service.push_records.side_effect = lambda r: time.sleep(10)

        worker = AsyncPushWorker(push_service=mock_service, max_queue_size=1)
        worker.start()

        # 先填满队列
        worker.enqueue([{"房源ID": "1"}])
        time.sleep(0.2)  # 等待 worker 取走第一条

        # 队列已满时再入队不应抛出异常
        try:
            worker.enqueue([{"房源ID": "2"}])
        except Exception:
            self.fail("enqueue should not raise exception when queue is full")

        worker.shutdown(timeout=1.0)


class TestAsyncPushWorkerCumulativeStats(unittest.TestCase):
    """验证跨批次累计统计：多次 30 条不应再显示为总计 30"""

    def test_cumulative_stats_across_batches(self):
        mock_service = MagicMock()
        # 每批入队 30 条，全部成功
        mock_service.push_records.return_value = PushResult(30, 30, 0, [])

        worker = AsyncPushWorker(push_service=mock_service, max_queue_size=100)
        worker.start()

        # 入队两批
        batch1 = [{"房源ID": str(i)} for i in range(30)]
        batch2 = [{"房源ID": str(i)} for i in range(30, 60)]
        worker.enqueue(batch1)
        worker.enqueue(batch2)

        worker.shutdown(timeout=5.0)
        time.sleep(0.5)

        # 累计应该 60 条而非 30
        self.assertEqual(worker._total_records, 60)
        self.assertEqual(worker._total_success, 60)
        self.assertEqual(worker._total_failed, 0)
        self.assertEqual(mock_service.push_records.call_count, 2)


class TestAsyncPushWorkerFailedRetry(unittest.TestCase):
    """验证失败批次会在下一批推送时合并重试，不再被沉没"""

    def test_failed_batch_retried_in_next_batch(self):
        mock_service = MagicMock()
        failed_records = [{"房源ID": str(i)} for i in range(30)]

        # 第 1 次推送：30 条全部失败（HTTP 500）
        first_result = PushResult(
            30, 0, 30,
            [PushError(i, str(i), "HTTP 500: 服务器内部错误") for i in range(30)],
            failed_records=list(failed_records),
        )
        # 第 2 次推送：合并后 60 条全部成功
        second_result = PushResult(60, 60, 0, [])
        mock_service.push_records.side_effect = [first_result, second_result]

        worker = AsyncPushWorker(push_service=mock_service, max_queue_size=100)
        worker.start()

        # 第 1 批：失败
        worker.enqueue(list(failed_records))
        time.sleep(0.5)  # 等待处理完成

        # 第 2 批：新数据进来，应该把失败的 30 条合并进来
        new_records = [{"房源ID": str(i)} for i in range(30, 60)]
        worker.enqueue(new_records)

        worker.shutdown(timeout=5.0)
        time.sleep(0.5)

        # 第 2 次推送应该是 60 条（30 失败重试 + 30 新数据）
        self.assertEqual(mock_service.push_records.call_count, 2)
        second_call_args = mock_service.push_records.call_args_list[1][0][0]
        self.assertEqual(len(second_call_args), 60)

        # 累计统计：失败 0（因为重试后成功），成功 60
        self.assertEqual(worker._total_records, 90)  # 30 + 60
        self.assertEqual(worker._total_success, 60)
        self.assertEqual(worker._total_failed, 0)

    def test_auth_failure_not_retried(self):
        """认证类失败（401/403）不应进入重试缓冲"""
        mock_service = MagicMock()
        failed_records = [{"房源ID": "1"}, {"房源ID": "2"}]
        first_result = PushResult(
            2, 0, 2,
            [PushError(0, "1", "API密钥认证失败（401 Unauthorized）"),
             PushError(1, "2", "API密钥认证失败（401 Unauthorized）")],
            failed_records=list(failed_records),
        )
        second_result = PushResult(2, 2, 0, [])
        mock_service.push_records.side_effect = [first_result, second_result]

        worker = AsyncPushWorker(push_service=mock_service, max_queue_size=100)
        worker.start()

        worker.enqueue(list(failed_records))
        time.sleep(0.3)
        worker.enqueue([{"房源ID": "3"}, {"房源ID": "4"}])

        worker.shutdown(timeout=5.0)
        time.sleep(0.3)

        # 第 2 次推送应该只有 2 条（新数据），认证失败的不重试
        second_call_args = mock_service.push_records.call_args_list[1][0][0]
        self.assertEqual(len(second_call_args), 2)

        # 累计失败应该 = 2（认证失败直接计入最终失败）
        self.assertEqual(worker._total_failed, 2)
        self.assertEqual(worker._total_success, 2)

    def test_retry_limit_drops_record(self):
        """达到 BATCH_RETRY_TIMES 上限后记录被丢弃，不再重试"""
        mock_service = MagicMock()
        failed_record = [{"房源ID": "1"}]
        # 同一条记录每次推送都失败
        fail_result = PushResult(
            1, 0, 1,
            [PushError(0, "1", "HTTP 500: 服务器内部错误")],
            failed_records=list(failed_record),
        )

        # 让 push_records 一直返回失败
        mock_service.push_records.return_value = fail_result

        with patch('pusher.async_push_worker.Config') as mock_config:
            mock_config.BATCH_RETRY_TIMES = 2  # 重试 2 次后丢弃
            worker = AsyncPushWorker(push_service=mock_service, max_queue_size=100)
            worker.start()

            # 第 1 次推送：失败，进入缓冲（retry_count=1）
            worker.enqueue(list(failed_record))
            time.sleep(0.3)

            # 第 2 次推送：合并重试，仍失败（retry_count=2）
            worker.enqueue([{"房源ID": "2"}])
            time.sleep(0.3)

            # 第 3 次推送：retry_count=2 >= 2，丢弃，不再进入缓冲
            worker.enqueue([{"房源ID": "3"}])
            time.sleep(0.3)

            worker.shutdown(timeout=5.0)
            time.sleep(0.3)

        # 累计失败应该 >= 1（记录1被丢弃）
        self.assertGreaterEqual(worker._total_failed, 1)


if __name__ == "__main__":
    unittest.main()
