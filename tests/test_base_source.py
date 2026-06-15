import sys
import os
import unittest

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from base_source import BaseDataSource


class TestableBaseDataSource(BaseDataSource):
    """可实例化的 BaseDataSource 子类，用于测试基类方法"""

    def get_source_name(self) -> str:
        return "测试数据源"

    def extract_houses(self, data):
        return []

    def get_field_mapping(self):
        return {}

    def get_base_detail_key(self):
        return ""

    def get_target_paths(self):
        return []

    def extract_field_value(self, house, base_detail, header):
        return ""


class TestFormatFloor(unittest.TestCase):

    def setUp(self):
        self.source = TestableBaseDataSource()

    def test_format_floor_both_values(self):
        result = self.source.format_floor("5", "18", None)
        self.assertEqual(result, "5/18")

    def test_format_floor_floor_str_fallback(self):
        result = self.source.format_floor(None, None, "中楼层/18层")
        self.assertEqual(result, "中楼层/18层")

    def test_format_floor_none_values(self):
        result = self.source.format_floor(None, None, None)
        self.assertEqual(result, "")

    def test_format_floor_empty_strings(self):
        result = self.source.format_floor("", "", "")
        self.assertEqual(result, "")

    def test_format_floor_only_building_floor(self):
        result = self.source.format_floor("5", None, "低楼层")
        self.assertEqual(result, "低楼层")

    def test_format_floor_only_total_floor(self):
        result = self.source.format_floor(None, "18", "高楼层/18层")
        self.assertEqual(result, "高楼层/18层")

    def test_format_floor_invalid_building_floor(self):
        result = self.source.format_floor("abc", "18", "低楼层/18层")
        self.assertEqual(result, "低楼层/18层")

    def test_format_floor_invalid_total_floor(self):
        result = self.source.format_floor("5", "abc", "中楼层")
        self.assertEqual(result, "中楼层")

    def test_format_floor_numeric_strings(self):
        result = self.source.format_floor("3", "12", None)
        self.assertEqual(result, "3/12")


class TestFormatTimestamp(unittest.TestCase):

    def setUp(self):
        self.source = TestableBaseDataSource()

    def test_format_timestamp_none(self):
        result = self.source.format_timestamp(None)
        self.assertEqual(result, "")

    def test_format_timestamp_millis(self):
        # 1728316800000 ms = 2024-10-07 16:00:00 UTC (depends on timezone)
        result = self.source.format_timestamp(1728316800000)
        self.assertNotEqual(result, "")
        self.assertIn("-", result)

    def test_format_timestamp_string_millis(self):
        result = self.source.format_timestamp("1728316800000")
        self.assertNotEqual(result, "")

    def test_format_timestamp_invalid_string(self):
        result = self.source.format_timestamp("not_a_timestamp")
        self.assertEqual(result, "not_a_timestamp")

    def test_format_timestamp_empty_string(self):
        result = self.source.format_timestamp("")
        self.assertEqual(result, "")

    def test_format_timestamp_zero(self):
        result = self.source.format_timestamp(0)
        self.assertNotEqual(result, "")


class TestNormalizeBooleanField(unittest.TestCase):

    def setUp(self):
        self.source = TestableBaseDataSource()

    def test_normalize_true_values_default(self):
        for val in ["有", "是", "1", "true", "True", "TRUE", "Y", "y"]:
            with self.subTest(val=val):
                result = self.source.normalize_boolean_field(val)
                self.assertEqual(result, "TRUE")

    def test_normalize_false_values_default(self):
        for val in ["无", "否", "0", "false", "False", "FALSE", "N", "n", ""]:
            with self.subTest(val=val):
                result = self.source.normalize_boolean_field(val)
                self.assertEqual(result, "FALSE")

    def test_normalize_unknown_value(self):
        result = self.source.normalize_boolean_field("maybe")
        self.assertEqual(result, "FALSE")

    def test_normalize_custom_true_values(self):
        result = self.source.normalize_boolean_field("yes", true_values={"yes"})
        self.assertEqual(result, "TRUE")

    def test_normalize_custom_false_values(self):
        result = self.source.normalize_boolean_field("no", false_values={"no"})
        self.assertEqual(result, "FALSE")

    def test_normalize_numeric_value(self):
        result = self.source.normalize_boolean_field(1)
        self.assertEqual(result, "TRUE")  # str(1) == "1" which is in default true_values

    def test_normalize_boolean_true(self):
        result = self.source.normalize_boolean_field(True)
        self.assertEqual(result, "TRUE")

    def test_normalize_boolean_false(self):
        result = self.source.normalize_boolean_field(False)
        self.assertEqual(result, "FALSE")


if __name__ == "__main__":
    unittest.main()
