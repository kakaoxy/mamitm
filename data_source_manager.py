# data_source_manager.py
import logging
import re
from typing import List, Optional, Dict
from interfaces import DataSource
from sources.registry import get_all_sources

logger = logging.getLogger(__name__)


class DataSourceManager:
    """数据源管理器，负责管理所有数据源实例"""
    
    def __init__(self):
        self.data_sources: Dict[str, DataSource] = {}
        self.path_to_source: Dict[str, DataSource] = {}
        self._path_pattern: Optional[re.Pattern] = None
        self._initialize_data_sources()
    
    def _initialize_data_sources(self):
        """初始化所有支持的数据源"""
        for name, source_cls in get_all_sources().items():
            source = source_cls()
            self.data_sources[source.get_source_name()] = source
            # 为每个路径建立映射
            for path in source.get_target_paths():
                self.path_to_source[path] = source
            logger.info(f"✅ 已加载数据源: {source.get_source_name()}")
        
        self._build_path_pattern()
    
    def _build_path_pattern(self):
        """将所有路径编译为单一正则表达式"""
        if not self.path_to_source:
            self._path_pattern = None
            return
        # 按长度降序排列，优先匹配更具体的路径
        sorted_paths = sorted(self.path_to_source.keys(), key=len, reverse=True)
        # 对每个路径进行 re.escape，用 | 连接
        pattern = '|'.join(re.escape(p) for p in sorted_paths)
        self._path_pattern = re.compile(pattern)
    
    def get_data_source_by_path(self, path: str) -> Optional[DataSource]:
        """根据请求路径获取对应的数据源"""
        # 精确匹配
        if path in self.path_to_source:
            return self.path_to_source[path]
        
        # 正则匹配
        if self._path_pattern is not None:
            match = self._path_pattern.search(path)
            if match:
                matched_path = match.group(0)
                return self.path_to_source.get(matched_path)
        
        return None
    
    def get_all_sources(self) -> List[DataSource]:
        """获取所有数据源"""
        return list(self.data_sources.values())
    
    def get_all_source_names(self) -> List[str]:
        """获取所有数据源名称"""
        return list(self.data_sources.keys())
