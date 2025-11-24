# main.py
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional, Set
from mitmproxy import http
from data_source_manager import DataSourceManager
from utils import write_to_csv_file, transform_house_records, DEFAULT_HEADERS
from pusher.data_push_service import DataPushService

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class MultiChannelHouseDataAddon:
    def __init__(self, csv_file_path: str = None, headers: List[str] = None,
                 enable_push: bool = True, api_url: str = None):
        self.csv_file_path = csv_file_path or f"multi_channel_house_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        self.headers = headers or DEFAULT_HEADERS
        self.processed_ids: Set[str] = set()
        self.data_source_manager = DataSourceManager()
        self.push_service = DataPushService(api_url=api_url, enabled=enable_push)
        self._init_csv_file()

        logging.info(f"✅ 多渠道房源数据抓取插件已启动")
        logging.info(f"📁 数据将保存至: {self.csv_file_path}")
        logging.info(f"🎯 支持数据源: {', '.join(self.data_source_manager.get_all_source_names())}")
        logging.info(f"📊 去重规则: 基于房源ID全局去重")
        logging.info(f"📤 API推送: {'启用' if enable_push else '禁用'}")
        if enable_push:
            logging.info(f"🌐 API地址: {api_url or '默认'}")
            logging.info(f"📦 推送策略: 抓取后实时推送（不依赖CSV）")

    def _init_csv_file(self) -> None:
        try:
            from utils import write_to_csv_file
            write_to_csv_file([], self.csv_file_path, self.headers, mode='w')
        except Exception as e:
            logging.error(f"CSV文件初始化失败: {e}")
            raise

    def _extract_house_id(self, house: Dict[str, Any], data_source) -> Optional[str]:
        """提取房源ID"""
        try:
            if data_source.get_base_detail_key():
                base_detail = house.get(data_source.get_base_detail_key(), {})
            else:
                base_detail = house
            
            field_mapping = data_source.get_field_mapping()
            house_id_field = field_mapping.get('房源ID')
            
            if data_source.get_base_detail_key():
                house_id = base_detail.get(house_id_field) or house.get(house_id_field)
            else:
                house_id = house.get(house_id_field)
            
            return str(house_id) if house_id else None
        except Exception as e:
            logging.error(f"❌ 提取房源ID失败: {e}", exc_info=True)
            return None

    def _parse_response_data(self, flow: http.HTTPFlow, data_source) -> List[Dict[str, Any]]:
        try:
            content_type = flow.response.headers.get('Content-Type', '')
            if 'application/json' not in content_type.lower():
                return []

            content = flow.response.content.decode('utf-8')
            data = __import__('json').loads(content)

            houses = data_source.extract_houses(data)
            if houses:
                logging.info(f"📦 从 {data_source.get_source_name()} 本次响应中提取到 {len(houses)} 条房源数据")
            return houses

        except Exception as e:
            logging.error(f"❌ 解析 {data_source.get_source_name()} 响应数据失败: {e}")
            return []

    def response(self, flow: http.HTTPFlow) -> None:
        data_source = self.data_source_manager.get_data_source_by_path(flow.request.path)
        if not data_source:
            return

        try:
            logging.info(f"🎯 捕获到 {data_source.get_source_name()} 搜索请求: {flow.request.url}")
            houses = self._parse_response_data(flow, data_source)
            if not houses:
                return

            # 先找出真正的新房源（基于当前已处理的ID）
            new_houses = []
            for house in houses:
                house_id = self._extract_house_id(house, data_source)
                if house_id and str(house_id) not in self.processed_ids:
                    new_houses.append(house)

            if not new_houses:
                logging.info(f"⚠️  {len(houses)} 条数据均已存在，无新增")
                return

            logging.info(f"📦 新房源 {len(new_houses)} 条，准备推送和保存...")
            
            # 先推送（在更新processed_ids之前）
            if self.push_service.enabled:
                self._push_new_records_direct(new_houses, data_source)
            
            # 再转换并保存（这会更新processed_ids）
            rows, new_count = transform_house_records(
                new_houses,
                self.headers,
                data_source,
                self.processed_ids
            )

            # 保存到CSV（备份）
            write_to_csv_file(rows, self.csv_file_path, self.headers, mode='a')
            logging.info(f"✅ {data_source.get_source_name()} 本次新增 {new_count} 条数据")
            logging.info(f"📊 累计已处理 {len(self.processed_ids)} 条唯一房源")

        except Exception as e:
            logging.exception(f"❌ 处理 {data_source.get_source_name()} 响应时发生错误: {e}")

    def _push_new_records_direct(self, houses: List[Dict[str, Any]], data_source) -> None:
        """
        直接从房源数据推送新增记录到API
        
        Args:
            houses: 房源数据列表
            data_source: 数据源对象
        """
        try:
            records = []
            for house in houses:
                # 获取基础详情
                if data_source.get_base_detail_key():
                    base_detail = house.get(data_source.get_base_detail_key(), {})
                else:
                    base_detail = house
                
                # 获取房源ID
                field_mapping = data_source.get_field_mapping()
                house_id_field = field_mapping.get('房源ID')
                
                if data_source.get_base_detail_key():
                    house_id = base_detail.get(house_id_field) or house.get(house_id_field)
                else:
                    house_id = house.get(house_id_field)
                
                if not house_id or str(house_id) in self.processed_ids:
                    continue
                
                # 构建记录
                record = self._build_record(house, base_detail, data_source, house_id)
                if record:
                    records.append(record)
            
            if not records:
                logging.info("📭 没有需要推送的新记录")
                return
            
            # 推送记录
            result = self.push_service.push_records(records)
            
            if result:
                logging.info(f"📤 推送完成: 成功 {result.success}, 失败 {result.failed}")
                if result.has_errors():
                    logging.warning(f"⚠️  推送失败详情: {len(result.errors)} 条错误")
            else:
                logging.warning("📤 推送未执行")
                
        except Exception as e:
            logging.exception(f"❌ 推送数据时发生错误: {e}")

    def _build_record(self, house: Dict[str, Any], base_detail: Dict[str, Any], 
                     data_source, house_id: str) -> Dict[str, Any]:
        """
        构建单个房源记录
        
        Args:
            house: 房源数据
            base_detail: 基础详情
            data_source: 数据源对象
            house_id: 房源ID
            
        Returns:
            构建的记录字典，如果构建失败则返回None
        """
        record = {}
        
        # 必填字段
        record["数据源"] = data_source.get_source_name()
        record["房源ID"] = str(house_id)
        record["状态"] = self._clean_value(data_source.extract_field_value(house, base_detail, "状态")) or "在售"
        record["小区名"] = self._clean_value(data_source.extract_field_value(house, base_detail, "小区名")) or ""
        
        # 室（整数）
        room_val = self._clean_value(data_source.extract_field_value(house, base_detail, "室"))
        try:
            record["室"] = int(float(room_val)) if room_val else 0
        except (ValueError, TypeError):
            record["室"] = 0
        
        record["朝向"] = self._clean_value(data_source.extract_field_value(house, base_detail, "朝向")) or ""
        record["楼层"] = self._clean_value(data_source.extract_field_value(house, base_detail, "楼层")) or ""
        
        # 面积（浮点数）
        area_val = self._clean_value(data_source.extract_field_value(house, base_detail, "面积"))
        try:
            record["面积"] = float(area_val) if area_val else 0.0
        except (ValueError, TypeError):
            record["面积"] = 0.0
        
        # 添加可选字段
        self._add_optional_fields(record, house, base_detail, data_source)
        
        # 处理状态相关字段
        self._handle_status_specific_fields(record, house, base_detail, data_source)
        
        return record

    def _add_optional_fields(self, record: Dict[str, Any], house: Dict[str, Any], 
                           base_detail: Dict[str, Any], data_source) -> None:
        """添加可选字段"""
        optional_fields = [
            "厅", "卫", "套内面积", "物业类型", "建筑年代", "建筑结构",
            "装修情况", "电梯", "产权性质", "产权年限", "上次交易", "供暖方式",
            "房源描述", "城市ID", "行政区", "商圈"
        ]
        
        for field in optional_fields:
            val = self._clean_value(data_source.extract_field_value(house, base_detail, field))
            if val is not None:
                # 特殊处理：电梯字段转布尔
                if field == "电梯":
                    record[field] = str(val).lower() in ("是", "true", "1", "yes", "有")
                # 整数字段
                elif field in ("厅", "卫", "建筑年代", "产权年限", "城市ID"):
                    try:
                        record[field] = int(float(val))
                    except (ValueError, TypeError):
                        pass  # 忽略转换失败的
                # 浮点数字段
                elif field in ("套内面积", "挂牌价", "成交价"):
                    try:
                        record[field] = float(val)
                    except (ValueError, TypeError):
                        pass  # 忽略转换失败的
                else:
                    record[field] = str(val)

    def _handle_status_specific_fields(self, record: Dict[str, Any], house: Dict[str, Any], 
                                     base_detail: Dict[str, Any], data_source) -> None:
        """处理状态相关字段"""
        status = record["状态"]
        if status == "在售":
            price = self._clean_value(data_source.extract_field_value(house, base_detail, "挂牌价"))
            if price:
                try:
                    record["挂牌价"] = float(price)
                except (ValueError, TypeError):
                    pass
            
            listed_time = self._clean_value(data_source.extract_field_value(house, base_detail, "上架时间"))
            if listed_time:
                parsed_date = self._parse_date(listed_time)
                if parsed_date:
                    record["上架时间"] = parsed_date
        elif status == "成交":
            deal_price = self._clean_value(data_source.extract_field_value(house, base_detail, "成交价"))
            if deal_price:
                try:
                    record["成交价"] = float(deal_price)
                except (ValueError, TypeError):
                    pass
            
            deal_time = self._clean_value(data_source.extract_field_value(house, base_detail, "成交时间"))
            if deal_time:
                parsed_date = self._parse_date(deal_time)
                if parsed_date:
                    record["成交时间"] = parsed_date

    def _clean_value(self, value):
        """清理空值"""
        if value == "" or (isinstance(value, str) and value.lower() in ("null", "none")):
            return None
        return value

    def _parse_date(self, date_str):
        """将日期字符串转为ISO格式"""
        if not date_str:
            return None
        if isinstance(date_str, datetime):
            return date_str.strftime("%Y-%m-%dT%H:%M:%S")
        for fmt in ("%Y.%m.%d", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(str(date_str), fmt)
                return dt.strftime("%Y-%m-%dT%H:%M:%S")
            except ValueError:
                continue
        return None

    def _push_new_records(self, rows: List[List[str]]) -> None:
        """
        推送新增记录到API（从CSV行数据）
        
        Args:
            rows: CSV行数据列表
        """
        try:
            # 将CSV行转换为字典格式
            records = []
            for row in rows:
                record = {self.headers[i]: row[i] for i in range(len(self.headers))}
                records.append(record)
            
            # 推送记录
            result = self.push_service.push_records(records)
            
            if result:
                logging.info(f"📤 推送完成: 成功 {result.success}, 失败 {result.failed}")
                if result.has_errors():
                    logging.warning(f"⚠️  推送失败详情: {len(result.errors)} 条错误")
            else:
                logging.warning("📤 推送未执行")
                
        except Exception as e:
            logging.exception(f"❌ 推送数据时发生错误: {e}")


def load(loader):
    loader.add_option(
        name="csv_file",
        typespec=str,
        default=f"multi_channel_house_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        help="输出的CSV文件名",
    )
    loader.add_option(
        name="enable_push",
        typespec=bool,
        default=True,
        help="是否启用API推送功能",
    )
    loader.add_option(
        name="api_url",
        typespec=str,
        default="",
        help="API推送地址（留空使用默认）",
    )


_addon_instance = None


def response(flow: http.HTTPFlow):
    global _addon_instance
    if _addon_instance is None:
        from mitmproxy.ctx import options
        _addon_instance = MultiChannelHouseDataAddon(
            csv_file_path=options.csv_file,
            enable_push=options.enable_push,
            api_url=options.api_url if options.api_url else None
        )
    _addon_instance.response(flow)