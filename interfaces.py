# interfaces.py
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Protocol


class DataSource(Protocol):
    """数据源协议，定义所有数据源必须实现的方法"""
    
    @abstractmethod
    def get_source_name(self) -> str:
        """返回数据源名称"""
        pass
    
    @abstractmethod
    def extract_houses(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从响应数据中提取房源列表"""
        pass
    
    @abstractmethod
    def get_field_mapping(self) -> Dict[str, str]:
        """返回字段映射关系"""
        pass
    
    @abstractmethod
    def get_base_detail_key(self) -> str:
        """返回基础详情的键名"""
        pass
    
    @abstractmethod
    def get_target_paths(self) -> List[str]:
        """返回需要监听的API路径列表"""
        pass
    
    @abstractmethod
    def extract_field_value(self, house: Dict, base_detail: Dict, header: str) -> str:
        """提取单个字段值"""
        pass