import sys
import os
import unittest
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.field_converter import (
    to_int, to_float, to_int_optional, to_float_optional, clean_value, parse_date,
    validate_push_record,
)


class TestToInt(unittest.TestCase):

    def test_valid_int(self):
        self.assertEqual(to_int(42), 42)

    def test_float_string(self):
        self.assertEqual(to_int("3.7"), 3)

    def test_none(self):
        self.assertEqual(to_int(None), 0)

    def test_empty_string(self):
        self.assertEqual(to_int(""), 0)

    def test_invalid_string(self):
        self.assertEqual(to_int("abc"), 0)

    def test_custom_default(self):
        self.assertEqual(to_int(None, default=-1), -1)


class TestToFloat(unittest.TestCase):

    def test_valid_float(self):
        self.assertEqual(to_float(3.14), 3.14)

    def test_int_string(self):
        self.assertEqual(to_float("42"), 42.0)

    def test_none(self):
        self.assertEqual(to_float(None), 0.0)

    def test_empty_string(self):
        self.assertEqual(to_float(""), 0.0)

    def test_invalid_string(self):
        self.assertEqual(to_float("abc"), 0.0)

    def test_custom_default(self):
        self.assertEqual(to_float(None, default=-1.0), -1.0)


class TestToIntOptional(unittest.TestCase):

    def test_valid_int(self):
        self.assertEqual(to_int_optional(42), 42)

    def test_float_string(self):
        self.assertEqual(to_int_optional("3.7"), 3)

    def test_none(self):
        self.assertIsNone(to_int_optional(None))

    def test_empty_string(self):
        self.assertIsNone(to_int_optional(""))

    def test_whitespace_string(self):
        self.assertIsNone(to_int_optional("   "))

    def test_invalid_string(self):
        self.assertIsNone(to_int_optional("abc"))


class TestToFloatOptional(unittest.TestCase):

    def test_valid_float(self):
        self.assertEqual(to_float_optional(3.14), 3.14)

    def test_int_string(self):
        self.assertEqual(to_float_optional("42"), 42.0)

    def test_none(self):
        self.assertIsNone(to_float_optional(None))

    def test_empty_string(self):
        self.assertIsNone(to_float_optional(""))

    def test_whitespace_string(self):
        self.assertIsNone(to_float_optional("   "))

    def test_invalid_string(self):
        self.assertIsNone(to_float_optional("abc"))


class TestCleanValue(unittest.TestCase):

    def test_none(self):
        self.assertIsNone(clean_value(None))

    def test_empty_string(self):
        self.assertIsNone(clean_value(""))

    def test_null_string(self):
        self.assertIsNone(clean_value("null"))

    def test_none_string(self):
        self.assertIsNone(clean_value("none"))

    def test_null_uppercase(self):
        self.assertIsNone(clean_value("NULL"))

    def test_none_uppercase(self):
        self.assertIsNone(clean_value("NONE"))

    def test_valid_string(self):
        self.assertEqual(clean_value("hello"), "hello")

    def test_string_with_whitespace(self):
        self.assertEqual(clean_value("  hello  "), "hello")

    def test_non_string(self):
        self.assertEqual(clean_value(42), 42)


class TestParseDate(unittest.TestCase):

    def test_dot_format(self):
        result = parse_date("2025.12.19")
        self.assertEqual(result, "2025-12-19T00:00:00")

    def test_dash_format(self):
        result = parse_date("2025-12-19")
        self.assertEqual(result, "2025-12-19T00:00:00")

    def test_datetime_object(self):
        dt = datetime(2025, 12, 19, 10, 30, 0)
        result = parse_date(dt)
        self.assertEqual(result, "2025-12-19T10:30:00")

    def test_none(self):
        self.assertIsNone(parse_date(None))

    def test_empty_string(self):
        self.assertIsNone(parse_date(""))

    def test_already_iso_format(self):
        result = parse_date("2025-12-19T10:30:00")
        self.assertEqual(result, "2025-12-19T10:30:00")

    def test_datetime_with_time(self):
        result = parse_date("2025.12.19 10:30")
        self.assertEqual(result, "2025-12-19T10:30:00")


class TestValidatePushRecord(unittest.TestCase):

    def test_valid_deal_record(self):
        record = {"状态": "成交", "面积": 60.0, "成交价": 400.0}
        self.assertIsNone(validate_push_record(record))

    def test_valid_on_sale_record(self):
        record = {"状态": "在售", "面积": 89.5, "挂牌价": 500.0}
        self.assertIsNone(validate_push_record(record))

    def test_masked_area_rejected(self):
        """网签脱敏面积 "8*" 转换后为 0，应被拒绝"""
        record = {"状态": "成交", "面积": 0.0, "成交价": 300.0}
        self.assertIn("面积", validate_push_record(record))

    def test_missing_area_rejected(self):
        record = {"状态": "成交", "成交价": 300.0}
        self.assertIn("面积", validate_push_record(record))

    def test_masked_deal_price_rejected(self):
        """网签脱敏成交价 "3**" 转换后为 0，应被拒绝"""
        record = {"状态": "成交", "面积": 60.0, "成交价": 0.0}
        self.assertIn("成交价", validate_push_record(record))

    def test_negative_deal_price_rejected(self):
        record = {"状态": "成交", "面积": 60.0, "成交价": -1.0}
        self.assertIn("成交价", validate_push_record(record))

    def test_missing_listing_price_rejected(self):
        record = {"状态": "在售", "面积": 89.5}
        self.assertIn("挂牌价", validate_push_record(record))


if __name__ == "__main__":
    unittest.main()
