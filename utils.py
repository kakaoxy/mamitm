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
    '房源描述', '城市ID', '行政区', '商圈', '图片链接'
]


class DataConversionError(Exception):
    """数据转换异常"""
    pass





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

        logging.error(f"❌ 写入CSV文件失败: {e}", exc_info=True)

        raise DataConversionError(f"写入CSV文件失败: {e}")