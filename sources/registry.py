# sources/registry.py
"""数据源注册器，使用装饰器模式自动注册数据源"""
import logging
from typing import Dict, Type

from interfaces import DataSource

logger = logging.getLogger(__name__)

_registry: Dict[str, Type[DataSource]] = {}


def register_source(name: str):
    """装饰器，将数据源类注册到全局注册表"""
    def decorator(cls: Type[DataSource]):
        if name in _registry:
            logger.warning("数据源 '%s' 已注册，将被覆盖", name)
        _registry[name] = cls
        return cls
    return decorator


def get_all_sources() -> Dict[str, Type[DataSource]]:
    """获取所有已注册的数据源类"""
    return dict(_registry)
