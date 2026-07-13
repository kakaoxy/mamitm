# pusher/async_push_worker.py
import logging
import queue
import threading
from typing import List, Dict, Any, Optional, Tuple

from config import Config
from pusher.data_push_service import DataPushService
from pusher.push_result import PushResult

logger = logging.getLogger(__name__)


# 认证类失败 reason 关键字。这类失败重试无意义（密钥不变还会再败），
# 直接计入最终失败，不再进入重试缓冲。
_AUTH_FAIL_KEYWORDS = ("认证", "API密钥", "401", "403", "Unauthorized", "Forbidden")


class AsyncPushWorker:
    """基于 queue.Queue + threading.Thread 的后台推送工作器

    职责：
    1. 异步消费入队记录并调用 DataPushService 推送。
    2. 维护跨批次累计统计（total / success / failed），避免每批日志
       误导用户以为只推了 30 条。
    3. 失败重试缓冲：HTTP 重试耗尽后，把失败记录并入下一批再次推送，
       达到 BATCH_RETRY_TIMES 上限后告警丢弃并计入最终失败。认证类
       失败（401/403）不重试。
    """

    def __init__(self, push_service: DataPushService, max_queue_size: int = 1000):
        self._push_service = push_service
        self._queue: queue.Queue = queue.Queue(maxsize=max_queue_size)
        self._thread: Optional[threading.Thread] = None
        self._shutdown_event = threading.Event()

        self._batch_retry_times = Config.BATCH_RETRY_TIMES
        # 跨批次累计统计（仅在 worker 线程与 shutdown 中读写，加锁保护）
        self._total_records = 0
        self._total_success = 0
        self._total_failed = 0
        # 重试缓冲：[(record, retry_count), ...]
        self._retry_buffer: List[Tuple[Dict[str, Any], int]] = []
        self._stats_lock = threading.Lock()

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

        # 关闭后检查未重试的失败记录，全部计入最终失败
        with self._stats_lock:
            pending = len(self._retry_buffer)
            if pending > 0:
                logger.warning(
                    f"⚠️  关闭时仍有 {pending} 条失败记录未完成重试，已计入最终失败统计"
                )
                self._total_failed += pending
                self._retry_buffer.clear()
            logger.info(
                f"🏁 推送线程最终统计: 累计 {self._total_records}, "
                f"成功 {self._total_success}, 失败 {self._total_failed}"
            )

    def _worker_loop(self) -> None:
        while not self._shutdown_event.is_set():
            try:
                records = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._process_records(records)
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
                self._process_records(records)
            except Exception as e:
                logger.exception("关闭时推送发生异常: %s", e)
            finally:
                self._queue.task_done()

    def _process_records(self, records: List[Dict[str, Any]]) -> None:
        """处理一批入队记录：合并待重试记录 → 推送 → 更新累计统计与重试缓冲"""
        # 取出待重试记录，与当前批次合并（让失败的先重试）
        with self._stats_lock:
            retry_pairs = list(self._retry_buffer)
            self._retry_buffer.clear()

        # id(record) -> 已重试次数，用于失败时判断是否还能再重试。
        # 全程保留同一 dict 引用（_push_in_batches 切片、_create_all_failed_result
        # 都是浅拷贝），所以 id() 在失败回填时仍有效。
        retry_count_by_id = {id(r): c for r, c in retry_pairs}
        merged = [r for r, _ in retry_pairs] + records
        if not merged:
            return

        result = self._push_service.push_records(merged)
        if result is None:
            # 推送未启用或入参为空，不计入统计
            return

        with self._stats_lock:
            self._total_records += result.total
            self._total_success += result.success

            # 处理失败记录：errors 与 failed_records 顺序对齐（见 ApiPusher 实现）
            dropped = 0
            newly_pending = 0
            for err, rec in zip(result.errors, result.failed_records):
                prev_retry = retry_count_by_id.get(id(rec), 0)

                # 认证类失败重试无意义
                if self._is_auth_failure(err.reason):
                    logger.error(
                        f"🔐 认证类失败，不再重试: {rec.get('房源ID', 'N/A')} - {err.reason}"
                    )
                    dropped += 1
                    continue

                # 已达重试上限 → 丢弃
                if prev_retry >= self._batch_retry_times:
                    logger.error(
                        f"🚫 记录重试 {self._batch_retry_times} 次仍失败，已丢弃: "
                        f"{rec.get('房源ID', 'N/A')} - {err.reason}"
                    )
                    dropped += 1
                    continue

                # 进入重试缓冲，等待下一批合并重试
                self._retry_buffer.append((rec, prev_retry + 1))
                newly_pending += 1

            # 孤儿失败：服务端报告失败但无法获取原始记录（如 index 越界），
            # 这类无法重试，直接计入最终失败。
            orphan_failed = result.failed - len(result.failed_records)
            if orphan_failed > 0:
                logger.warning(
                    f"⚠️  有 {orphan_failed} 条失败记录无法获取原始数据，无法重试，已计入最终失败"
                )
                dropped += orphan_failed

            self._total_failed += dropped
            pending_total = len(self._retry_buffer)

        logger.info(
            f"🎉 累计推送统计: 总计 {self._total_records}, "
            f"成功 {self._total_success}, 失败 {self._total_failed}, "
            f"待重试 {pending_total}"
        )

    def _is_auth_failure(self, reason: str) -> bool:
        """判断失败原因是否为认证类（重试无意义）"""
        if not reason:
            return False
        reason_lower = reason.lower()
        return any(kw.lower() in reason_lower for kw in _AUTH_FAIL_KEYWORDS)
