# pusher/push_result.py
from typing import List, Optional

class PushError:
    def __init__(self, index: int, source_property_id: str, reason: str):
        self.index = index
        self.source_property_id = source_property_id
        self.reason = reason

class PushResult:
    def __init__(self, total: int, success: int, failed: int, errors: List[PushError]):
        self.total = total
        self.success = success
        self.failed = failed
        self.errors = errors

    def has_errors(self) -> bool:
        return self.failed > 0