import logging
from typing import List, Dict, Any, Optional
from base_source import BaseDataSource
from sources.registry import register_source

@register_source("网签")
class RabbitDataSource(BaseDataSource):
    """
    兔博士(Rabbit) 数据源实现
    """

    def get_source_name(self) -> str:
        return "网签"

    def extract_houses(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        # Check result code
        if data.get('resultCode') != 0:
            return []
        
        # Extract house list
        house_list = data.get('body', {}).get('houseList', [])
        
        # Filter logic from user request: must have contractRealPrice and bargainId
        valid_houses = []
        for item in house_list:
            if item.get('contractRealPrice') and item.get('bargainId'):
                valid_houses.append(item)
                
        return valid_houses

    def get_field_mapping(self) -> Dict[str, str]:
        return {
            "房源ID": "bargainId"
        }

    def get_base_detail_key(self) -> str:
        return ""  # Flat structure

    def get_target_paths(self) -> List[str]:
        return ["rabbit/v1/deal/searchDeal"]

    def extract_field_value(self, house: Dict, base_detail: Dict, header: str) -> str:
        if header == "状态":
            return "成交"
        elif header == "小区名":
            return house.get("houseName")
        elif header == "室":
            return house.get("roomInfo")
        elif header == "面积":
            return house.get("bargainArea")
        elif header == "成交价":
            val = house.get("contractRealPrice")
            # User example: "sold_price_wan" -> float(item.get('contractRealPrice', 0) or 0)
            # HouseService handles float conversion, so just return the value
            return val
        elif header == "成交时间":
            # User example: 2025.12.19. HouseService._parse_date supports dotted format.
            return house.get("dealTime")
        elif header == "楼层":
            return house.get("floorTag")
        elif header == "房源描述":
            # User example mapping agentName to listing_remarks
            agent_name = house.get("agentName", "")
            return f"中介公司: {agent_name}" if agent_name and agent_name.strip() else ""
        elif header == "城市ID":
            return house.get("cityId")
        elif header == "行政区":
            return self._parse_district(house.get("districtPlateName", ""))
        elif header == "商圈":
            return self._parse_biz_circle(house.get("districtPlateName", ""))
        
        # Default fallback for mapped fields or direct access
        mapping = self.get_field_mapping()
        if header in mapping:
            return house.get(mapping[header])
        
        return house.get(header)

    def _parse_district(self, district_plate: str) -> str:
        """
        处理区域拆分 (闸北-彭浦 -> 闸北区)
        """
        if district_plate and '-' in district_plate:
            parts = district_plate.split('-')
            # 尝试补全"区"字 (User logic)
            district = parts[0]
            if district and not district.endswith("区"):
                district += "区"
            return district
        return ""

    def _parse_biz_circle(self, district_plate: str) -> str:
        """
        处理区域拆分 (闸北-彭浦 -> 彭浦)
        """
        if district_plate and '-' in district_plate:
            parts = district_plate.split('-')
            if len(parts) > 1:
                return parts[1]
        return ""
