# sources/pacific.py
from typing import List, Dict, Any
from base_source import BaseDataSource
from sources.registry import register_source


@register_source("太平洋")
class PacificDataSource(BaseDataSource):
    """太平洋数据源实现"""
    
    def get_source_name(self) -> str:
        return "太平洋"
    
    def extract_houses(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从太平洋响应中提取房源列表"""
        # 太平洋API的典型结构
        result = data.get("data", {})
        if "house_list" in result:
            return result["house_list"]
        elif "list" in result:
            return result["list"]
        elif "data_list" in result:
            return result["data_list"]
        elif "items" in result:
            return result["items"]
        else:
            # 尝试直接从data获取列表
            if isinstance(result, list):
                return result
            # 尝试从更深层结构获取
            for key in ["list", "house_list", "data_list", "items", "result"]:
                if key in result:
                    return result[key]
        return []
    
    def get_field_mapping(self) -> Dict[str, str]:
        return {
            '房源ID': 'house_id',  # 或者 'id', 'houseId'
            '小区名': 'community',
            '室': 'bedroom_num',
            '厅': 'livingroom_num',
            '卫': 'bathroom_num',
            '朝向': 'direction',
            '面积': 'area_size',
            '挂牌价': 'price',
            '上架时间': 'publish_date',  # 或者 'publish_time'
            '物业类型': 'property_type',
            '建筑年代': 'build_year',
            '建筑结构': 'structure',
            '装修情况': 'decoration_status',
            '电梯': 'elevator',
            '产权性质': 'property_right',
            '行政区': 'district',
            '商圈': 'business_circle'
        }
    
    def get_base_detail_key(self) -> str:
        return ""  # 太平洋数据通常直接在房屋对象中
    
    def get_target_paths(self) -> List[str]:
        return [
            "/api/house/search",
            "/house/list",
            "/ershoufang/search",
            "/api/ershoufang/list",
            "/house/ershoufang/search"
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
            if field_name == 'house_id':
                possible_fields.extend(['id', 'houseId', 'house_code'])
            elif field_name == 'community':
                possible_fields.extend(['community_name', 'xiaoqu', 'estate_name'])
            elif field_name == 'bedroom_num':
                possible_fields.extend(['bedroom', 'room_count', 'bedrooms'])
            elif field_name == 'livingroom_num':
                possible_fields.extend(['livingroom', 'parlor_count', 'living_rooms'])
            elif field_name == 'bathroom_num':
                possible_fields.extend(['bathroom', 'toilet_count', 'bathrooms'])
            elif field_name == 'area_size':
                possible_fields.extend(['area', 'build_area', 'house_area'])
            elif field_name == 'publish_date':
                possible_fields.extend(['publish_time', 'create_time', 'add_time'])
            elif field_name == 'elevator':
                possible_fields.extend(['has_elevator', 'is_elevator', 'elevator_info'])
            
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
            building_floor = house.get('floor_no') or house.get('current_floor') or house.get('floor')
            total_floor = house.get('total_floor_num') or house.get('total_floor') or house.get('max_floor')
            floor_str = house.get('floor_desc') or f"{building_floor}/{total_floor}" if building_floor and total_floor else ""
            return self.format_floor(str(building_floor) if building_floor else None, 
                                   str(total_floor) if total_floor else None, 
                                   floor_str)
        
        return ""