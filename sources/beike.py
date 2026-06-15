# sources/beike.py

from typing import List, Dict, Any
from base_source import BaseDataSource
from sources.registry import register_source
import logging

logger = logging.getLogger(__name__)


@register_source("贝壳")
class BeikeDataSource(BaseDataSource):
    """贝壳（微信小程序）数据源实现 —— 严格按用户提供的字段映射"""

    def get_source_name(self) -> str:
        return "贝壳"

    def extract_houses(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从贝壳响应中提取 data.list 下的房源列表"""
        try:
            # 路径: data → list
            house_list = data.get("data", {}).get("list", [])
            if not isinstance(house_list, list):
                return []
            return house_list
        except Exception as e:
            logger.error(f"解析房源列表时出错: {e}")
            return []

    def get_field_mapping(self) -> Dict[str, str]:
        """
        返回字段映射关系，主要用于获取房源ID。
        其他字段通过硬编码方式在 extract_field_value 中处理。
        """
        return {
            '房源ID': 'house_code',   # 明确指定房源ID对应的字段名
        }

    def get_base_detail_key(self) -> str:
        return ""  # 所有字段均在 house 对象内

    def get_target_paths(self) -> List[str]:
        return [
            "/es/ershou-xcx/ershoufang/search"
        ]

    def _safe_get_nested(self, obj: Dict, path: str, default=None):
        """
        安全获取嵌套字段，支持 a/b/c 或 a.b.c 格式
        """
        keys = path.replace('/', '.').split('.')
        for key in keys:
            if isinstance(obj, dict) and key in obj:
                obj = obj[key]
            else:
                return default
        return obj

    def extract_field_value(self, house: Dict, base_detail: Dict, header: str) -> str:
        # 固定字段
        if header == '数据源':
            return self.get_source_name()
        if header == '状态':
            return "在售"
        if header == '卫':
            return "1"  # 默认1卫

        # 动态字段：按您提供的路径提取
        value = None

        if header == '房源ID':
            value = house.get("house_code")
        elif header == '小区名':
            value = house.get("resblock_name")
        elif header == '室':
            value = house.get("frame_bedroom_num")
        elif header == '厅':
            value = house.get("frame_hall_num")
        elif header == '朝向':
            value = house.get("orientation")
        elif header == '面积':
            value = house.get("house_area")
        elif header == '挂牌价':
            value = house.get("list_price")
        elif header == '上架时间':
            timestamp_str = house.get("list_time")
            if timestamp_str:
                # 假设是 "2025.10.08" 这种格式
                return timestamp_str
            return ""
        elif header == '物业类型':
            value = house.get("house_type")
        elif header == '建筑结构':
            explain_infos = house.get("explainInfos", {})
            building_type_info = explain_infos.get("building_type", {})
            value = building_type_info.get("title")
        elif header == '房源描述':
            value = house.get("title")
        elif header == '行政区':
            value = house.get("district_name")
        elif header == '商圈':
            value = house.get("businessDistrict")
        elif header == '图片链接':
            # 从 picture_uri_list 获取图片链接列表
            picture_uri_list = house.get("picture_uri_list", [])
            if isinstance(picture_uri_list, list) and picture_uri_list:
                # 返回图片URL列表
                return picture_uri_list
            return ""

        # 楼层：拼接 floor_level / floor_total
        elif header == '楼层':
            floor_level = house.get("floor_level")
            floor_total = house.get("floor_total")
            if floor_level is not None and floor_total is not None:
                value = f"{floor_level}/{floor_total}"
            else:
                value = ""

        # 其他字段（套内面积、成交价等）未提供，留空
        else:
            value = ""

        # 统一处理 None 和空值
        if value is None or value == "":
            return ""
        return str(value).strip()