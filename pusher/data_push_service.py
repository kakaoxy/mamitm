# pusher/data_push_service.py
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
import csv
import json
from datetime import datetime

from pusher.api_pusher import ApiPusher
from pusher.push_result import PushResult
from config import Config

logger = logging.getLogger(__name__)


class DataPushService:
    """数据推送服务，负责将CSV数据转换为API格式并推送"""
    
    def __init__(self, api_url: str = None, enabled: bool = True):
        """
        初始化数据推送服务
        
        Args:
            api_url: API推送地址
            enabled: 是否启用推送
        """
        self.api_pusher = ApiPusher(api_url)
        self.enabled = enabled
        self.batch_size = Config.MAX_BATCH_SIZE
        
    def push_from_csv(self, csv_file_path: str) -> Optional[PushResult]:
        """
        从CSV文件读取数据并推送到API
        
        Args:
            csv_file_path: CSV文件路径
            
        Returns:
            PushResult或None（如果未启用推送）
        """
        if not self.enabled:
            logger.info("📴 数据推送功能未启用")
            return None
            
        try:
            records = self._read_and_convert_csv(csv_file_path)
            if not records:
                logger.info(f"📭 CSV文件 {csv_file_path} 中没有可推送的数据")
                return None
                
            return self._push_in_batches(records)
            
        except Exception as e:
            logger.exception(f"💥 推送CSV数据时发生异常: {e}")
            return None
    
    def push_records(self, records: List[Dict[str, Any]]) -> Optional[PushResult]:
        """
        直接推送记录列表
        
        Args:
            records: 房源记录列表
            
        Returns:
            PushResult或None（如果未启用推送）
        """
        if not self.enabled:
            logger.info("📴 数据推送功能未启用")
            return None
            
        if not records:
            logger.info("📭 没有可推送的数据")
            return None
            
        try:
            return self._push_in_batches(records)
        except Exception as e:
            logger.exception(f"💥 推送记录时发生异常: {e}")
            return None
    
    def _read_and_convert_csv(self, csv_file_path: str) -> List[Dict[str, Any]]:
        """
        读取CSV文件并转换为API格式
        
        Args:
            csv_file_path: CSV文件路径
            
        Returns:
            API格式的记录列表
        """
        records = []
        path = Path(csv_file_path)
        
        if not path.exists():
            logger.warning(f"⚠️  CSV文件不存在: {csv_file_path}")
            return records
        
        logger.info(f"📖 正在读取CSV文件: {csv_file_path}")
        
        try:
            with path.open('r', encoding='utf-8-sig') as file:
                reader = csv.DictReader(file)
                for row in reader:
                    record = self._convert_csv_row_to_api_format(row)
                    if record:
                        records.append(record)
        except Exception as e:
            logger.error(f"❌ 读取CSV文件失败: {csv_file_path}, 错误: {e}", exc_info=True)
            return []
        
        logger.info(f"📊 成功转换 {len(records)} 条记录")
        return records
    
    def _convert_csv_row_to_api_format(self, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        将CSV行转换为API格式
        
        Args:
            row: CSV行数据（从CSV读取的字符串格式）
            
        Returns:
            API格式的记录或None（如果数据无效）
        """
        try:
            # 清理空值
            cleaned_row = {k: self._clean_value(v) for k, v in row.items()}
            
            # 验证必填字段
            if not self._validate_required_fields(cleaned_row):
                return None
            
            # 获取并验证状态
            status = cleaned_row.get('状态', '')
            if not self._validate_status_fields(cleaned_row, status):
                return None
            
            # 构建API记录
            record = self._build_basic_record(cleaned_row, status)
            
            # 添加可选字段
            self._add_optional_fields_to_record(record, cleaned_row)
            
            # 添加状态特定字段
            self._add_status_specific_fields(record, cleaned_row, status)
            
            return record

        except Exception as e:
            logger.warning(f"⚠️  转换CSV行失败: {e}, 数据: {row.get('房源ID', '未知ID')}")
            return None

    def _validate_required_fields(self, cleaned_row: Dict[str, Any]) -> bool:
        """验证基础必填字段"""
        required_fields = ['数据源', '房源ID', '状态', '小区名', '室', '朝向', '楼层', '面积']
        for field in required_fields:
            if not cleaned_row.get(field):
                logger.warning(f"⚠️  记录缺少必填字段 '{field}': {cleaned_row.get('房源ID', '未知ID')}")
                return False
        return True

    def _validate_status_fields(self, cleaned_row: Dict[str, Any], status: str) -> bool:
        """验证状态特定的必填字段"""
        if status == '在售':
            if not cleaned_row.get('挂牌价') or not cleaned_row.get('上架时间'):
                logger.warning(f"⚠️  在售记录缺少必填字段: {cleaned_row.get('房源ID', '未知ID')}")
                return False
        elif status == '成交':
            if not cleaned_row.get('成交价') or not cleaned_row.get('成交时间'):
                logger.warning(f"⚠️  成交记录缺少必填字段: {cleaned_row.get('房源ID', '未知ID')}")
                return False
        else:
            logger.warning(f"⚠️  未知的状态 '{status}': {cleaned_row.get('房源ID', '未知ID')}")
            return False
        return True

    def _build_basic_record(self, cleaned_row: Dict[str, Any], status: str) -> Dict[str, Any]:
        """构建API记录的基础字段"""
        return {
            '数据源': cleaned_row['数据源'],
            '房源ID': cleaned_row['房源ID'],
            '状态': status,
            '小区名': cleaned_row['小区名'],
            '室': self._parse_int(cleaned_row['室']),
            '朝向': cleaned_row['朝向'],
            '楼层': cleaned_row['楼层'],
            '面积': self._parse_float(cleaned_row['面积']),
        }

    def _add_optional_fields_to_record(self, record: Dict[str, Any], cleaned_row: Dict[str, Any]) -> None:
        """向记录中添加可选字段"""
        optional_fields_config = [
            ('厅', 'int'), ('卫', 'int'), ('套内面积', 'float'), ('物业类型', 'str'),
            ('建筑年代', 'int'), ('建筑结构', 'str'), ('装修情况', 'str'), ('产权性质', 'str'),
            ('产权年限', 'int'), ('上次交易', 'str'), ('供暖方式', 'str'), ('房源描述', 'str'),
            ('城市ID', 'int'), ('行政区', 'str'), ('商圈', 'str')
        ]
        
        for field, field_type in optional_fields_config:
            value = cleaned_row.get(field)
            if value is not None:
                self._add_optional_field(record, field, value, field_type)
        
        # 特殊处理电梯字段（转为布尔值）
        elevator_value = cleaned_row.get('电梯')
        if elevator_value is not None and elevator_value != '':
            record['电梯'] = self._parse_elevator_boolean(elevator_value)

    def _add_status_specific_fields(self, record: Dict[str, Any], cleaned_row: Dict[str, Any], status: str) -> None:
        """添加状态特定字段"""
        if status == '在售':
            record['挂牌价'] = self._parse_float(cleaned_row['挂牌价'])
            record['上架时间'] = self._format_datetime(cleaned_row['上架时间'])
        elif status == '成交':
            record['成交价'] = self._parse_float(cleaned_row['成交价'])
            record['成交时间'] = self._format_datetime(cleaned_row['成交时间'])
            # 成交记录也可能有上架时间
            if cleaned_row.get('上架时间'):
                record['上架时间'] = self._format_datetime(cleaned_row['上架时间'])
    
    def _push_in_batches(self, records: List[Dict[str, Any]]) -> PushResult:
        """
        分批推送记录
        
        Args:
            records: 要推送的记录列表
            
        Returns:
            PushResult
        """
        total = len(records)
        all_errors = []
        total_success = 0
        total_failed = 0
        
        logger.info(f"📤 准备分批推送 {total} 条记录（每批 {self.batch_size} 条）")
        
        for i in range(0, total, self.batch_size):
            batch = records[i:i + self.batch_size]
            batch_num = i // self.batch_size + 1
            batch_size = len(batch)
            
            logger.info(f"📦 推送第 {batch_num} 批，共 {batch_size} 条记录")
            
            result = self.api_pusher.push_batch(batch)
            
            total_success += result.success
            total_failed += result.failed
            all_errors.extend(result.errors)
            
            if result.has_errors():
                logger.warning(f"⚠️  第 {batch_num} 批推送完成: 成功 {result.success}, 失败 {result.failed}")
            else:
                logger.info(f"✅ 第 {batch_num} 批推送完成: 成功 {result.success}, 失败 {result.failed}")
        
        final_result = PushResult(total, total_success, total_failed, all_errors)
        
        logger.info(f"🎉 推送完成总结: 总计 {total}, 成功 {total_success}, 失败 {total_failed}")
        if final_result.has_errors():
            logger.warning(f"❌ 失败详情: {len(all_errors)} 条错误")
        
        return final_result
    
    def _parse_int(self, value: str) -> Optional[int]:
        """解析整数字段"""
        if not value or value.strip() == '':
            return None
        try:
            return int(float(value))
        except (ValueError, TypeError):
            return None
    
    def _parse_float(self, value: str) -> Optional[float]:
        """解析浮点数字段"""
        if not value or value.strip() == '':
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
    
    def _parse_boolean(self, value: str) -> Optional[bool]:
        """解析布尔字段"""
        if not value or value.strip() == '':
            return None
        true_values = {"有", "是", "1", "true", "True", "TRUE", "Y", "y", "TRUE"}
        false_values = {"无", "否", "0", "false", "False", "FALSE", "N", "n", "", "FALSE"}
        
        str_value = value.strip()
        if str_value in true_values:
            return True
        elif str_value in false_values:
            return False
        else:
            logger.warning(f"⚠️  未知的布尔值: '{value}'，设为None")
            return None
    
    def _clean_value(self, value: Any) -> Optional[str]:
        """清理CSV中的空值"""
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if stripped == "" or stripped.lower() in ("null", "none"):
                return None
            return stripped
        return str(value)

    def _add_optional_field(self, record: Dict[str, Any], field_name: str,
                           value: Any, value_type: str = 'str') -> None:
        """
        添加可选字段到记录中（仅当值非空时）
        
        Args:
            record: 目标记录字典
            field_name: 字段名
            value: 字段值
            value_type: 值类型（str/int/float）
        """
        if value is None or value == '':
            return
        
        try:
            if value_type == 'int':
                parsed_value = self._parse_int(value)
                if parsed_value is not None:
                    record[field_name] = parsed_value
            elif value_type == 'float':
                parsed_value = self._parse_float(value)
                if parsed_value is not None:
                    record[field_name] = parsed_value
            else:  # str
                record[field_name] = str(value)
        except (ValueError, TypeError):
            # 如果转换失败，跳过该字段
            pass

    def _parse_elevator_boolean(self, value: Any) -> bool:
        """特殊处理电梯字段（转为布尔值）"""
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        
        str_value = str(value).strip().lower()
        true_values = {"有", "是", "true", "1", "yes", "y"}
        return str_value in true_values
    
    def _format_datetime(self, value: str) -> str:
        """
        格式化日期时间字符串为ISO格式
        
        Args:
            value: 日期时间字符串
            
        Returns:
            ISO格式的日期时间字符串
        """
        if not value or value.strip() == '':
            return ''
        
        # 如果已经是ISO格式，直接返回
        if 'T' in value and len(value) >= 16:
            return value
        
        # 尝试解析常见格式
        formats = [
            '%Y-%m-%d %H:%M:%S',
            '%Y-%m-%d %H:%M',
            '%Y.%m.%d %H:%M:%S',
            '%Y.%m.%d %H:%M',
            '%Y/%m/%d %H:%M:%S',
            '%Y/%m/%d %H:%M',
            '%Y-%m-%d',
            '%Y.%m.%d',
            '%Y/%m/%d',
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(value.strip(), fmt)
                return dt.strftime('%Y-%m-%dT%H:%M:%S')
            except ValueError:
                continue
        
        # 如果无法解析，返回原值（让API端处理）
        logger.warning(f"⚠️  无法解析日期时间格式: '{value}'，使用原值")
        return value