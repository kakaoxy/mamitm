# sources/__init__.py
from sources.registry import register_source, get_all_sources

# 导入所有数据源模块以触发 @register_source 装饰器注册
import sources.beike
import sources.pacific
import sources.rabbit
import sources.woaiwojia
