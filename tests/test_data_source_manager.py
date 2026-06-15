import sys
import os
import unittest
from unittest.mock import patch, MagicMock

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_source_manager import DataSourceManager
from interfaces import DataSource


class TestDataSourceManager(unittest.TestCase):

    def _create_manager_with_mock_sources(self):
        """创建一个使用 mock 数据源的 DataSourceManager，避免依赖真实注册表"""
        source1 = MagicMock(spec=DataSource)
        source1.get_source_name.return_value = "测试源A"
        source1.get_target_paths.return_value = ["/api/test/a"]

        source2 = MagicMock(spec=DataSource)
        source2.get_source_name.return_value = "测试源B"
        source2.get_target_paths.return_value = ["/api/test/b", "/api/test/c"]

        mock_registry = {
            "测试源A": type(source1),
            "测试源B": type(source2),
        }

        with patch('data_source_manager.get_all_sources', return_value={
            "测试源A": MagicMock(return_value=source1),
            "测试源B": MagicMock(return_value=source2),
        }):
            manager = DataSourceManager()

        # 手动设置数据源以避免注册表依赖
        manager.data_sources = {"测试源A": source1, "测试源B": source2}
        manager.path_to_source = {
            "/api/test/a": source1,
            "/api/test/b": source2,
            "/api/test/c": source2,
        }
        manager._build_path_pattern()
        return manager, source1, source2

    def test_get_source_by_exact_path(self):
        manager, source1, source2 = self._create_manager_with_mock_sources()
        result = manager.get_data_source_by_path("/api/test/a")
        self.assertEqual(result, source1)

    def test_get_source_by_fuzzy_path(self):
        manager, source1, source2 = self._create_manager_with_mock_sources()
        # 路径包含已注册路径，应能模糊匹配
        result = manager.get_data_source_by_path("/some/prefix/api/test/a/suffix")
        self.assertEqual(result, source1)

    def test_get_source_no_match(self):
        manager, source1, source2 = self._create_manager_with_mock_sources()
        result = manager.get_data_source_by_path("/unknown/path")
        self.assertIsNone(result)

    def test_get_all_source_names(self):
        manager, source1, source2 = self._create_manager_with_mock_sources()
        names = manager.get_all_source_names()
        self.assertIsInstance(names, list)
        self.assertIn("测试源A", names)
        self.assertIn("测试源B", names)


if __name__ == "__main__":
    unittest.main()
