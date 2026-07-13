# pusher/push_result.py
from typing import List, Optional, Dict, Any

class PushError:
    def __init__(self, index: int, source_property_id: str, reason: str):
        self.index = index
        self.source_property_id = source_property_id
        self.reason = reason

class PushResult:
    def __init__(self, total: int, success: int, failed: int,
                 errors: List[PushError],
                 failed_records: Optional[List[Dict[str, Any]]] = None):
        self.total = total
        self.success = success
        self.failed = failed
        self.errors = errors
        # 失败记录的原始数据，供上层（如 AsyncPushWorker）做跨批次重试使用。
        # 未提供时按 failed 数量默认为空列表，避免破坏旧调用方。
        self.failed_records: List[Dict[str, Any]] = failed_records or []

    def has_errors(self) -> bool:
        return self.failed > 0
