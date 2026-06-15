import sys
import os
import unittest

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from interfaces import DataSource
from sources.registry import register_source, get_all_sources, _registry


class TestRegistry(unittest.TestCase):

    def setUp(self):
        # 保存原始注册表状态
        self._original_registry = dict(_registry)

    def tearDown(self):
        # 恢复原始注册表状态
        _registry.clear()
        _registry.update(self._original_registry)

    def test_register_and_get(self):
        @register_source("测试源")
        class TestSource(DataSource):
            def get_source_name(self): return "测试源"
            def extract_houses(self, data): return []
            def get_field_mapping(self): return {}
            def get_base_detail_key(self): return ""
            def get_target_paths(self): return []
            def extract_field_value(self, house, base_detail, header): return ""

        sources = get_all_sources()
        self.assertIn("测试源", sources)
        self.assertEqual(sources["测试源"], TestSource)

    def test_abc_enforcement(self):
        """实例化未实现 DataSource 抽象方法的类应抛出 TypeError"""
        with self.assertRaises(TypeError):
            class IncompleteSource(DataSource):
                pass
            IncompleteSource()


if __name__ == "__main__":
    unittest.main()
