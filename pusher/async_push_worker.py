# pusher/async_push_worker.py
import logging
import queue
import threading
from typing import List, Dict, Any, Optional

from pusher.data_push_service import DataPushService

logger = logging.getLogger(__name__)


class AsyncPushWorker:
    """基于 queue.Queue + threading.Thread 的后台推送工作器"""

    def __init__(self, push_service: DataPushService, max_queue_size: int = 1000):
        self._push_service = push_service
        self._queue: queue.Queue = queue.Queue(maxsize=max_queue_size)
        self._thread: Optional[threading.Thread] = None
        self._shutdown_event = threading.Event()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._shutdown_event.clear()
        self._thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._thread.start()
        logger.info("异步推送工作线程已启动")

    def enqueue(self, records: List[Dict[str, Any]]) -> None:
        if not records:
            return
        try:
            self._queue.put_nowait(records)
        except queue.Full:
            logger.warning("推送队列已满，丢弃当前批次数据（%d 条）", len(records))

    def shutdown(self, timeout: float = 10.0) -> None:
        logger.info("异步推送工作线程正在关闭...")
        self._shutdown_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
            if self._thread.is_alive():
                logger.warning("异步推送工作线程未能在 %.1f 秒内退出", timeout)
            else:
                logger.info("异步推送工作线程已退出")

    def _worker_loop(self) -> None:
        while not self._shutdown_event.is_set():
            try:
                records = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._push_service.push_records(records)
            except Exception as e:
                logger.exception("后台推送发生异常: %s", e)
            finally:
                self._queue.task_done()

        # flush remaining items
        while not self._queue.empty():
            try:
                records = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                self._push_service.push_records(records)
            except Exception as e:
                logger.exception("关闭时推送发生异常: %s", e)
            finally:
                self._queue.task_done()
