import unittest
import sys
import os

# Add parent directory to path so imports work
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Dict, Any
from services.house_service import HouseService


class MockDataSourceFull:
    """完整模拟数据源，支持可选字段和状态特定字段"""

    def __init__(self, field_values=None):
        self._field_values = field_values or {}

    def get_source_name(self) -> str:
        return "Test Source"

    def get_field_mapping(self) -> Dict[str, str]:
        return {"房源ID": "id"}

    def get_base_detail_key(self) -> str:
        return ""

    def extract_field_value(self, house: Dict, base_detail: Dict, header: str) -> str:
        return self._field_values.get(header, "")


class MockDataSource:
    def get_source_name(self) -> str:
        return "Test Source"
    
    def get_field_mapping(self) -> Dict[str, str]:
        return {"房源ID": "id"}
    
    def get_base_detail_key(self) -> str:
        return ""
    
    def extract_field_value(self, house: Dict, base_detail: Dict, header: str) -> str:
        if header == "状态": return house.get("status", "在售")
        if header == "小区名": return house.get("community", "Unknown")
        if header == "室": return house.get("rooms", 0)
        return str(house.get(header, ""))

class TestHouseService(unittest.TestCase):
    def setUp(self):
        self.headers = ["数据源", "房源ID", "状态", "小区名", "室"]
        self.service = HouseService(self.headers)
        self.data_source = MockDataSource()

    def test_process_houses_basic(self):
        houses = [
            {"id": "1", "status": "在售", "community": "A", "rooms": 2},
            {"id": "2", "status": "在售", "community": "B", "rooms": 3}
        ]
        processed_ids = set()
        
        records, rows, count = self.service.process_houses(houses, self.data_source, processed_ids)
        
        self.assertEqual(count, 2)
        self.assertEqual(len(records), 2)
        self.assertEqual(len(rows), 2)
        self.assertIn("1", processed_ids)
        self.assertIn("2", processed_ids)
        
        self.assertEqual(records[0]["房源ID"], "1")
        self.assertEqual(records[0]["小区名"], "A")
        self.assertEqual(records[0]["室"], 2)

    def test_deduplication(self):
        houses = [
            {"id": "1", "status": "在售", "community": "A"},
            {"id": "1", "status": "在售", "community": "A"} # Duplicate in input
        ]
        processed_ids = set()
        
        records, rows, count = self.service.process_houses(houses, self.data_source, processed_ids)
        
        self.assertEqual(count, 1)
        self.assertIn("1", processed_ids)

    def test_existing_processed_ids(self):
        houses = [{"id": "1", "status": "在售"}]
        processed_ids = {"1"}
        
        records, rows, count = self.service.process_houses(houses, self.data_source, processed_ids)
        
        self.assertEqual(count, 0)
        self.assertEqual(len(records), 0)


class TestHouseServiceAddOptionalFields(unittest.TestCase):
    """测试 _add_optional_fields 方法"""

    def setUp(self):
        self.headers = ["数据源", "房源ID", "状态", "小区名", "室", "朝向", "楼层", "面积",
                        "厅", "卫", "套内面积", "物业类型", "建筑年代", "建筑结构",
                        "装修情况", "电梯", "产权性质", "产权年限", "上次交易", "供暖方式",
                        "房源描述", "城市ID", "行政区", "商圈", "图片链接"]
        self.service = HouseService(self.headers)

    def test_add_optional_fields_int_fields(self):
        field_values = {
            "厅": "2", "卫": "1", "建筑年代": "2005", "产权年限": "70", "城市ID": "110000"
        }
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertEqual(record["厅"], 2)
        self.assertEqual(record["卫"], 1)
        self.assertEqual(record["建筑年代"], 2005)
        self.assertEqual(record["产权年限"], 70)
        self.assertEqual(record["城市ID"], 110000)

    def test_add_optional_fields_float_fields(self):
        field_values = {"套内面积": "75.5"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertAlmostEqual(record["套内面积"], 75.5)

    def test_add_optional_fields_str_fields(self):
        field_values = {
            "物业类型": "住宅", "建筑结构": "钢混", "装修情况": "精装",
            "产权性质": "商品房", "上次交易": "2023-01-01", "供暖方式": "集中供暖",
            "房源描述": "好房", "行政区": "朝阳", "商圈": "望京"
        }
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertEqual(record["物业类型"], "住宅")
        self.assertEqual(record["建筑结构"], "钢混")
        self.assertEqual(record["装修情况"], "精装")
        self.assertEqual(record["产权性质"], "商品房")
        self.assertEqual(record["行政区"], "朝阳")
        self.assertEqual(record["商圈"], "望京")

    def test_add_optional_fields_elevator_true(self):
        field_values = {"电梯": "是"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertTrue(record["电梯"])

    def test_add_optional_fields_elevator_false(self):
        field_values = {"电梯": "否"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertFalse(record["电梯"])

    def test_add_optional_fields_picture_link_list(self):
        field_values = {"图片链接": ["http://img1.jpg", "http://img2.jpg"]}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertEqual(record["图片链接"], ["http://img1.jpg", "http://img2.jpg"])

    def test_add_optional_fields_picture_link_string(self):
        field_values = {"图片链接": "http://img1.jpg"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertEqual(record["图片链接"], "http://img1.jpg")

    def test_add_optional_fields_empty_values_skipped(self):
        field_values = {"厅": "", "物业类型": ""}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._add_optional_fields(record, {}, {}, data_source)

        self.assertNotIn("厅", record)
        self.assertNotIn("物业类型", record)


class TestHouseServiceHandleStatusSpecificFields(unittest.TestCase):
    """测试 _handle_status_specific_fields 方法"""

    def setUp(self):
        self.headers = ["数据源", "房源ID", "状态", "小区名", "室", "朝向", "楼层", "面积",
                        "挂牌价", "上架时间", "成交价", "成交时间"]
        self.service = HouseService(self.headers)

    def test_on_sale_status_fields(self):
        field_values = {"挂牌价": "500", "上架时间": "2025-01-01"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._handle_status_specific_fields(record, {}, {}, data_source)

        self.assertAlmostEqual(record["挂牌价"], 500.0)
        self.assertIn("上架时间", record)

    def test_on_sale_status_fields_empty_price(self):
        field_values = {"挂牌价": "", "上架时间": "2025-01-01"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._handle_status_specific_fields(record, {}, {}, data_source)

        self.assertNotIn("挂牌价", record)

    def test_on_sale_status_fields_empty_time(self):
        field_values = {"挂牌价": "500", "上架时间": ""}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "在售", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._handle_status_specific_fields(record, {}, {}, data_source)

        self.assertNotIn("上架时间", record)

    def test_deal_status_fields(self):
        field_values = {"成交价": "450", "成交时间": "2025-03-01"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "成交", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._handle_status_specific_fields(record, {}, {}, data_source)

        self.assertAlmostEqual(record["成交价"], 450.0)
        self.assertIn("成交时间", record)

    def test_deal_status_fields_empty_price(self):
        field_values = {"成交价": "", "成交时间": "2025-03-01"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "成交", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._handle_status_specific_fields(record, {}, {}, data_source)

        self.assertNotIn("成交价", record)

    def test_deal_status_fields_empty_time(self):
        field_values = {"成交价": "450", "成交时间": ""}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "成交", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._handle_status_specific_fields(record, {}, {}, data_source)

        self.assertNotIn("成交时间", record)

    def test_other_status_no_fields_added(self):
        field_values = {"挂牌价": "500", "成交价": "450"}
        data_source = MockDataSourceFull(field_values)
        record = {"数据源": "Test", "房源ID": "1", "状态": "其他", "小区名": "A", "室": 3, "朝向": "南", "楼层": "5/18", "面积": 89.5}

        self.service._handle_status_specific_fields(record, {}, {}, data_source)

        self.assertNotIn("挂牌价", record)
        self.assertNotIn("成交价", record)


if __name__ == '__main__':
    unittest.main()
