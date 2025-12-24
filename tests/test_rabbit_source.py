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
        self.assertEqual(self.source.extract_field_value(house, base_detail, "面积"), "63")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "成交价"), "150")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "成交时间"), "2025.12.19")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "行政区"), "闸北区")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "商圈"), "彭浦")
        self.assertEqual(self.source.extract_field_value(house, base_detail, "房源描述"), "") # agentName is " "

    def test_agent_name_extraction(self):
        house = {"agentName": "菁英"}
        self.assertEqual(self.source.extract_field_value(house, {}, "房源描述"), "中介公司: 菁英")

if __name__ == '__main__':
    unittest.main()
