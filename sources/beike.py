# sources/beike.py
from typing import List, Dict, Any
from base_source import BaseDataSource


class BeikeDataSource(BaseDataSource):
    """贝壳数据源实现"""
    
    def get_source_name(self) -> str:
        return "贝壳"
    
    def extract_houses(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从贝壳响应中提取房源列表"""
        # 贝壳API的典型结构
        result = data.get("data", {})
        if "list" in result:
            return result["list"]
        elif "ershoufang" in result and "list" in result["ershoufang"]:
            return result["ershoufang"]["list"]
        elif "data" in result and "list" in result["data"]:
            return result["data"]["list"]
        else:
            # 尝试直接从data获取列表
            if isinstance(result, list):
                return result
            # 尝试从更深层结构获取
            for key in ["list", "house_list", "data_list", "houseInfoList"]:
                if key in result:
                    return result[key]
        return []
    
    def get_field_mapping(self) -> Dict[str, str]:
        return {
            '房源ID': 'house_code',  # 或者 'id', 'houseId'
            '小区名': 'xiaoqu_name',
            '室': 'room_count',
            '厅': 'parlor_count', 
            '卫': 'toilet_count',
            '朝向': 'orientation',
            '面积': 'area',
            '挂牌价': 'price',
            '上架时间': 'publish_time',  # 或者 'publishTime'
            '物业类型': 'house_type',
            '建筑年代': 'build_year',
            '建筑结构': 'build_structure',
            '装修情况': 'decoration',
            '电梯': 'has_elevator',
            '产权性质': 'property_right',
            '行政区': 'district_name',
            '商圈': 'bizcircle_name'
        }
    
    def get_base_detail_key(self) -> str:
        return ""  # 贝壳数据通常直接在房屋对象中
    
    def get_target_paths(self) -> List[str]:
        return [
            "/ershoufang/search", 
            "/api/house/list",
            "/ershoufang/v2/search",
            "/house/ershoufang/search",
            "/ershoufang/search/list"
        ]
    
    def extract_field_value(self, house: Dict, base_detail: Dict, header: str) -> str:
        if header == '数据源':
            return self.get_source_name()
        
        if header == '状态':
            return "在售"
        
        if header in self.get_field_mapping():
            field_name = self.get_field_mapping()[header]
            # 尝试多个可能的字段名
            possible_fields = [field_name]
            if field_name == 'house_code':
                possible_fields.extend(['id', 'houseId', 'house_code'])
            elif field_name == 'xiaoqu_name':
                possible_fields.extend(['xiaoqu', 'community_name', 'communityName'])
            elif field_name == 'room_count':
                possible_fields.extend(['bedroom_count', 'bedroomNum', 'bedrooms'])
            elif field_name == 'parlor_count':
                possible_fields.extend(['livingroom_count', 'livingroomNum', 'livingRooms'])
            elif field_name == 'toilet_count':
                possible_fields.extend(['bathroom_count', 'bathroomNum', 'bathrooms'])
            elif field_name == 'area':
                possible_fields.extend(['build_area', 'house_area', 'area_size'])
            elif field_name == 'publish_time':
                possible_fields.extend(['publishTime', 'publish_date', 'create_time'])
            elif field_name == 'has_elevator':
                possible_fields.extend(['elevator', 'is_elevator', 'elevatorInfo'])
            
            # 按优先级查找字段值
            value = None
            for field in possible_fields:
                if field in house:
                    value = house[field]
                    break
                if field in base_detail:
                    value = base_detail[field]
                    break
            
            if value is not None:
                # 特殊处理时间字段
                if header == '上架时间':
                    return self.format_timestamp(value)
                # 特殊处理电梯字段
                elif header == '电梯':
                    return self.normalize_boolean_field(value)
                else:
                    return str(value) if value not in (None, "") else ""
        
        # 处理楼层信息
        if header == '楼层':
            floor_info = house.get('floor_info', {})
            building_floor = floor_info.get('current_floor') or house.get('floor_no') or house.get('floor')
            total_floor = floor_info.get('total_floor') or house.get('total_floor_num') or house.get('totalFloor')
            floor_str = house.get('floor_desc') or f"{building_floor}/{total_floor}" if building_floor and total_floor else ""
            return self.format_floor(str(building_floor) if building_floor else None, 
                                   str(total_floor) if total_floor else None, 
                                   floor_str)
        
        return ""