import unittest
import sys
import os

# Add parent directory to path so imports work
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sources.rabbit import RabbitDataSource

class TestRabbitDataSource(unittest.TestCase):
    def setUp(self):
        self.source = RabbitDataSource()
        self.sample_data = {
            "resultCode": 0,
            "body": {
                "houseList": [
                    {
                        "bargainId": 10937841,
                        "houseName": "共康四村",
                        "districtPlateName": "闸北-彭浦",
                        "roomInfo": "2",
                        "bargainArea": "63",
                        "agentName": " ",
                        "dealTime": "2025.12.19",
                        "contractRealPrice": "150",
                        "dealTag": {"dealOrEvalSinPrice": "23809.52"},
                        "floorTag": "中楼层"
                    },
                    {
                        "bargainId": None, # Should be skipped
                        "contractRealPrice": "100"
                    }
                ]
            }
        }

    def test_extract_houses(self):
        houses = self.source.extract_houses(self.sample_data)
        self.assertEqual(len(houses), 1)
        self.assertEqual(houses[0]["bargainId"], 10937841)

    def test_field_extraction(self):
        house = self.sample_data["body"]["houseList"][0]
        base_detail = {} # API is flat
        
        self.assertEqual(self.source.extract_field_value(house, base_detail, "状态"), "成交")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "小区名"), "共康四村")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "室"), "2")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "面积"), "63.00")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "成交价"), "150")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "成交时间"), "2025.12.19")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "行政区"), "闸北区")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "商圈"), "彭浦")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "房源描述"), "") # agentName is " "

    def test_agent_name_extraction(self):
        house = {"agentName": "菁英"}
        self.assertEqual(self.source.extract_field_value(house, {}, "房源描述"), "中介公司: 菁英")

    def test_building_and_agent_name_extraction(self):
        """楼栋号和中介公司同时存在时"""
        house = {"building": "283", "agentName": "菁英"}
        self.assertEqual(self.source.extract_field_value(house, {}, "房源描述"), "楼栋号: 283 | 中介公司: 菁英")

    def test_building_only_extraction(self):
        """仅存在楼栋号时"""
        house = {"building": "283"}
        self.assertEqual(self.source.extract_field_value(house, {}, "房源描述"), "楼栋号: 283")

    def test_building_with_empty_agent_name(self):
        """楼栋号存在但中介公司为空/空白时"""
        house = {"building": "283", "agentName": " "}
        self.assertEqual(self.source.extract_field_value(house, {}, "房源描述"), "楼栋号: 283")

    def test_area_fallback_when_unit_price_missing(self):
        """缺少单价时，应回退到原始的 bargainArea"""
        house = {
            "contractRealPrice": "150",
            "bargainArea": "63"
        }
        self.assertEqual(self.source.extract_field_value(house, {}, "面积"), "63")

    def test_area_fallback_when_unit_price_invalid(self):
        """单价无效时，应回退到原始的 bargainArea"""
        house = {
            "contractRealPrice": "150",
            "dealTag": {"dealOrEvalSinPrice": "invalid"},
            "bargainArea": "63"
        }
        self.assertEqual(self.source.extract_field_value(house, {}, "面积"), "63")

    def test_area_fallback_when_unit_price_zero(self):
        """单价为0时，应回退到原始的 bargainArea"""
        house = {
            "contractRealPrice": "150",
            "dealTag": {"dealOrEvalSinPrice": "0"},
            "bargainArea": "63"
        }
        self.assertEqual(self.source.extract_field_value(house, {}, "面积"), "63")

    def test_area_fallback_when_total_price_missing(self):
        """缺少总价时，应回退到原始的 bargainArea"""
        house = {
            "dealTag": {"dealOrEvalSinPrice": "23809.52"},
            "bargainArea": "63"
        }
        self.assertEqual(self.source.extract_field_value(house, {}, "面积"), "63")

    def test_area_calculation_with_deal_tag(self):
        """使用 dealTag.dealOrEvalSinPrice 计算面积"""
        house = {
            "contractRealPrice": "163",
            "bargainArea": "53",
            "dealTag": {"dealOrEvalSinPrice": "30812"}
        }
        # (163 * 10000) / 30812 = 52.90...
        self.assertEqual(self.source.extract_field_value(house, {}, "面积"), "52.90")

    def test_area_calculation_with_eval_tag_fallback(self):
        """dealTag 缺失时，使用 evalTag.dealOrEvalSinPrice 计算面积"""
        house = {
            "contractRealPrice": "163",
            "bargainArea": "53",
            "evalTag": {"dealOrEvalSinPrice": "43523"}
        }
        # (163 * 10000) / 43523 = 37.45...
        self.assertEqual(self.source.extract_field_value(house, {}, "面积"), "37.45")

    def test_deal_tag_priority_over_eval_tag(self):
        """dealTag 和 evalTag 同时存在时，优先使用 dealTag"""
        house = {
            "contractRealPrice": "163",
            "bargainArea": "53",
            "dealTag": {"dealOrEvalSinPrice": "30812"},
            "evalTag": {"dealOrEvalSinPrice": "43523"}
        }
        # (163 * 10000) / 30812 = 52.90...
        self.assertEqual(self.source.extract_field_value(house, {}, "面积"), "52.90")

if __name__ == '__main__':
    unittest.main()
