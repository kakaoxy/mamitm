# sources/woaiwojia.py
from typing import List, Dict, Any
from base_source import BaseDataSource
from sources.registry import register_source


@register_source("我爱我家")
class WoaiwojiaDataSource(BaseDataSource):
    """我爱我家数据源实现"""
    
    def get_source_name(self) -> str:
        return "我爱我家"
    
    def extract_houses(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从我爱我家响应中提取房源列表"""
        module_list = data.get("data", {}).get("moduleList", [])
        for module in module_list:
            if str(module.get("moduleType")) == "2":
                return module.get("secondList", [])
        return []
    
    def get_field_mapping(self) -> Dict[str, str]:
        return {
            '房源ID': 'housesid',
            '小区名': 'communityname',
            '室': 'bedroom',
            '厅': 'livingroom',
            '卫': 'toilet',
            '朝向': 'heading',
            '面积': 'buildarea',
            '挂牌价': 'price',
            '上架时间': 'firstuptime',
            '物业类型': 'housetype',
            '建筑年代': 'buildyear',
            '建筑结构': 'floortype',
            '装修情况': 'decoratelevel',
            '电梯': 'elevatornum',
            '产权性质': 'rightprop',
            '行政区': 'qyname',
            '商圈': 'sqname'
        }
    
    def get_base_detail_key(self) -> str:
        return "BaseDetail"
    
    def get_target_paths(self) -> List[str]:
        return ["/appapi/v2/search/outcome"]
    
    def extract_field_value(self, house: Dict, base_detail: Dict, header: str) -> str:
        if header == '数据源':
            return self.get_source_name()
        
        if header == '状态':
            return "在售"
        
        if header == '楼层':
            return self.format_floor(
                base_detail.get('buildingfloor'),
                base_detail.get('houseallfloor'),
                base_detail.get('floorStr')
            )
        
        if header == '上架时间':
            field_name = self.get_field_mapping().get(header)
            value = base_detail.get(field_name)
            if value is None:
                value = house.get(field_name)
            return self.format_timestamp(value)
        
        if header == '电梯':
            field_name = self.get_field_mapping().get(header)
            value = base_detail.get(field_name)
            if value is None:
                value = house.get(field_name, "")
            return self.normalize_boolean_field(value)
        
        if header in self.get_field_mapping():
            field_name = self.get_field_mapping()[header]
            value = base_detail.get(field_name)
            if value is None:
                value = house.get(field_name, "")
            return str(value) if value not in (None, "") else ""
        
        # 处理图片链接字段
        if header == '图片链接':
            # 从 BaseDetail/imgs 获取图片链接
            imgs = base_detail.get("imgs", [])
            if isinstance(imgs, list) and imgs:
                return imgs
            return ""
        
        return ""