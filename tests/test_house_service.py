import unittest
import sys
import os

# Add parent directory to path so imports work
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import List, Dict, Any
from services.house_service import HouseService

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

if __name__ == '__main__':
    unittest.main()
