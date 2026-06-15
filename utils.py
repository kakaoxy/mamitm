# utils.py
import csv
import logging
from collections import deque
from pathlib import Path
from typing import List, Dict, Any, Set, Optional
from interfaces import DataSource

logger = logging.getLogger(__name__)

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


class BoundedSet:
    """有界去重集合，超出容量时按 FIFO 淘汰最旧条目"""

    def __init__(self, capacity: int = 100_000):
        self._capacity = capacity
        self._set: set = set()
        self._queue: deque = deque()

    def __contains__(self, item: str) -> bool:
        return item in self._set

    def __len__(self) -> int:
        return len(self._set)

    def add(self, item: str) -> None:
        if item in self._set:
            return
        if len(self._set) >= self._capacity:
            oldest = self._queue.popleft()
            self._set.discard(oldest)
        self._set.add(item)
        self._queue.append(item)


class BufferedCsvWriter:
    """CSV 缓冲写入器，累积到 flush_interval 条或手动 flush/close 时批量写入"""

    def __init__(self, csv_file_path: str, headers: List[str],
                 flush_interval: int = 50):
        self._path = Path(csv_file_path)
        self._headers = headers
        self._flush_interval = flush_interval
        self._buffer: List[List[str]] = []
        self._header_written = False

    def write(self, rows: List[List[str]]) -> None:
        """写入行到缓冲区，满时自动 flush"""
        self._buffer.extend(rows)
        if len(self._buffer) >= self._flush_interval:
            self.flush()

    def flush(self) -> None:
        """将缓冲区数据写入文件"""
        if not self._buffer:
            return
        try:
            file_exists = self._path.exists()
            with self._path.open('a', newline='', encoding='utf-8-sig') as file:
                writer = csv.writer(file)
                if not file_exists or not self._header_written:
                    writer.writerow(self._headers)
                    self._header_written = True
                writer.writerows(self._buffer)
            self._buffer.clear()
        except Exception as e:
            logger.error(f"❌ 写入CSV文件失败: {e}", exc_info=True)
            raise DataConversionError(f"写入CSV文件失败: {e}")

    def close(self) -> None:
        """关闭写入器，flush 剩余数据"""
        self.flush()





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

        logger.error(f"❌ 写入CSV文件失败: {e}", exc_info=True)

        raise DataConversionError(f"写入CSV文件失败: {e}")