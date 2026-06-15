# services/field_converter.py
"""公共字段转换模块，统一 HouseService 和 DataPushService 中的转换逻辑"""
import logging
from datetime import datetime
from typing import Any, Optional

logger = logging.getLogger(__name__)


def to_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value)) if value else default
    except (ValueError, TypeError):
        return default


def to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value) if value else default
    except (ValueError, TypeError):
        return default


def to_int_optional(value: Any) -> Optional[int]:
    """解析整数字段，空值返回 None（用于 DataPushService）"""
    if value is None:
        return None
    if isinstance(value, str) and value.strip() == '':
        return None
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return None


def to_float_optional(value: Any) -> Optional[float]:
    """解析浮点数字段，空值返回 None（用于 DataPushService）"""
    if value is None:
        return None
    if isinstance(value, str) and value.strip() == '':
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def clean_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "" or stripped.lower() in ("null", "none"):
            return None
        return stripped
    return value


_DATE_FORMATS = [
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%d %H:%M',
    '%Y.%m.%d %H:%M:%S',
    '%Y.%m.%d %H:%M',
    '%Y/%m/%d %H:%M:%S',
    '%Y/%m/%d %H:%M',
    '%Y-%m-%d',
    '%Y.%m.%d',
    '%Y/%m/%d',
]


def parse_date(date_str: Any) -> Optional[str]:
    """解析日期字符串为 ISO 格式，无法解析时返回 None"""
    if not date_str:
        return None
    if isinstance(date_str, datetime):
        return date_str.strftime("%Y-%m-%dT%H:%M:%S")
    str_val = str(date_str).strip()
    if not str_val:
        return None
    # 如果已经是 ISO 格式，直接返回
    if 'T' in str_val and len(str_val) >= 16:
        return str_val
    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(str_val, fmt)
            return dt.strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
    return None
