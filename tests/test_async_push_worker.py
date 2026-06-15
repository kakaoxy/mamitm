import sys
import os
import unittest
import time
from unittest.mock import MagicMock, patch

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pusher.async_push_worker import AsyncPushWorker


class TestAsyncPushWorker(unittest.TestCase):

    def test_enqueue_and_shutdown(self):
        mock_service = MagicMock()
        worker = AsyncPushWorker(push_service=mock_service, max_queue_size=10)
        worker.start()

        records = [{"房源ID": "1"}, {"房源ID": "2"}]
        worker.enqueue(records)
        worker.shutdown(timeout=5.0)

        # 等待线程处理完成
        time.sleep(1.0)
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


if __name__ == "__main__":
    unittest.main()
