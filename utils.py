# utils.py
import csv
import logging
from pathlib import Path
from typing import List, Dict, Any, Set
from interfaces import DataSource

DEFAULT_HEADERS = [
    '数据源', '房源ID', '状态', '小区名', '室', '厅', '卫', '朝向',
    '楼层', '面积', '套内面积', '挂牌价', '上架时间', '成交价',
    '成交时间', '物业类型', '建筑年代', '建筑结构', '装修情况',
    '电梯', '产权性质', '产权年限', '上次交易', '供暖方式',
    '房源描述', '城市ID', '行政区', '商圈'
]


class DataConversionError(Exception):
    """数据转换异常"""
    pass


def transform_house_records(houses: List[Dict[str, Any]],
                           headers: List[str],
                           data_source: DataSource,
                           processed_ids: Set[str]) -> tuple[List[List[str]], int]:
    """
    转换房源数据为CSV行格式，并基于房源ID全局去重
    """
    new_rows = []
    new_count = 0

    for house in houses:
        # 根据数据源类型决定如何获取基础详情
        # logging.info(f"  示例房源keys: {list(house.keys())}")
        # logging.info(f"  示例 house_code: {repr(house.get('house_code'))}")
        if data_source.get_base_detail_key():
            base_detail = house.get(data_source.get_base_detail_key(), {})
        else:
            base_detail = house  # 直接使用房屋对象作为基础详情
        

        # 获取房源ID
        field_mapping = data_source.get_field_mapping()
        house_id_field = field_mapping.get('房源ID')
        
        if data_source.get_base_detail_key():
            house_id = base_detail.get(house_id_field) or house.get(house_id_field)
        else:
            house_id = house.get(house_id_field)
        
        if not house_id:
            logging.warning(f"⚠️  {data_source.get_source_name()} 房源缺少 ID，跳过")
            continue

        if house_id in processed_ids:
            logging.debug(f"{data_source.get_source_name()} 房源ID {house_id} 已存在，跳过")
            continue

        record = {
            header: data_source.extract_field_value(house, base_detail, header)
            for header in headers
        }
        row = [record[header] for header in headers]
        new_rows.append(row)

        processed_ids.add(str(house_id))
        new_count += 1

    return new_rows, new_count


def write_to_csv_file(rows: List[List[str]], csv_file_path: str,
                     headers: List[str], mode: str = 'a') -> None:
    """写入CSV文件（带BOM以支持Excel）"""
    try:
        path = Path(csv_file_path)
        file_exists = path.exists()

        with path.open(mode, newline='', encoding='utf-8-sig') as file:
            writer = csv.writer(file)
            if mode == 'w' or not file_exists:
                writer.writerow(headers)
            writer.writerows(rows)

    except Exception as e:
        raise DataConversionError(f"写入CSV文件失败: {e}")