# base_source.py
import logging
from abc import ABC
from typing import Optional, Set, Any
from datetime import datetime
from interfaces import DataSource

logger = logging.getLogger(__name__)


class BaseDataSource(DataSource):
    """数据源抽象基类，提供通用功能实现"""
    
    def format_floor(self, building_floor: Optional[str], total_floor: Optional[str],
                    floor_str: Optional[str]) -> str:
        """格式化楼层信息，优先级: building_floor/total_floor > floor_str"""
        try:
            bf = int(building_floor) if building_floor else None
            tf = int(total_floor) if total_floor else None
            if bf is not None and tf is not None:
                return f"{bf}/{tf}"
        except (ValueError, TypeError):
            pass
        return floor_str or ""
    
    def format_timestamp(self, value: Any, format_str: str = '%Y-%m-%d') -> str:
        """格式化时间戳"""
        if value is None:
            return ""
        
        try:
            # 尝试解析毫秒时间戳
            timestamp_ms = int(value)
            dt = datetime.fromtimestamp(timestamp_ms / 1000)
            return dt.strftime(format_str)
        except (ValueError, TypeError, OSError) as e:
            logger.warning(f"⚠️ 时间戳解析失败: {value}, 错误: {e}", exc_info=True)
            return str(value) if value else ""
    
    def normalize_boolean_field(self, value: Any, true_values: Set[str] = None, 
                               false_values: Set[str] = None) -> str:
        """标准化布尔字段"""
        if true_values is None:
            true_values = {"有", "是", "1", "true", "True", "TRUE", "Y", "y"}
        if false_values is None:
            false_values = {"无", "否", "0", "false", "False", "FALSE", "N", "n", ""}
        
        str_value = str(value).strip()
        if str_value in true_values:
            return "TRUE"
        elif str_value in false_values:
            return "FALSE"
        else:
            logger.warning(f"⚠️ 布尔字段出现未知值: '{value}'，默认设为 FALSE")
            return "FALSE"
