# data_source_manager.py
import logging
from typing import List, Optional, Dict
from interfaces import DataSource
from sources.woaiwojia import WoaiwojiaDataSource
from sources.beike import BeikeDataSource
from sources.pacific import PacificDataSource


class DataSourceManager:
    """数据源管理器，负责管理所有数据源实例"""
    
    def __init__(self):
        self.data_sources: Dict[str, DataSource] = {}
        self.path_to_source: Dict[str, DataSource] = {}
        self._initialize_data_sources()
    
    def _initialize_data_sources(self):
        """初始化所有支持的数据源"""
        sources = [
            WoaiwojiaDataSource(),
            BeikeDataSource(),
            PacificDataSource()
        ]
        
        for source in sources:
            self.data_sources[source.get_source_name()] = source
            # 为每个路径建立映射
            for path in source.get_target_paths():
                self.path_to_source[path] = source
            logging.info(f"✅ 已加载数据源: {source.get_source_name()}")
    
    def get_data_source_by_path(self, path: str) -> Optional[DataSource]:
        """根据请求路径获取对应的数据源"""
        # 精确匹配
        if path in self.path_to_source:
            return self.path_to_source[path]
        
        # 模糊匹配（包含关系）
        for source_path, source in self.path_to_source.items():
            if source_path in path:
                return source
        
        return None
    
    def get_all_sources(self) -> List[DataSource]:
        """获取所有数据源"""
        return list(self.data_sources.values())
    
    def get_all_source_names(self) -> List[str]:
        """获取所有数据源名称"""
        return list(self.data_sources.keys())