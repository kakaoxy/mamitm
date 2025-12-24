# main.py
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional, Set
from mitmproxy import http
from data_source_manager import DataSourceManager
from utils import write_to_csv_file, DEFAULT_HEADERS
from pusher.data_push_service import DataPushService
from services.house_service import HouseService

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
        self.house_service = HouseService(self.headers)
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
            write_to_csv_file([], self.csv_file_path, self.headers, mode='w')
        except Exception as e:
            logging.error(f"CSV文件初始化失败: {e}")
            raise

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

            # Process houses using HouseService
            new_records, new_rows, new_count = self.house_service.process_houses(
                houses, data_source, self.processed_ids
            )

            if not new_records:
                logging.info(f"⚠️  {len(houses)} 条数据均已存在，无新增")
                return

            logging.info(f"📦 新房源 {len(new_records)} 条，准备推送和保存...")
            
            # Push to API
            if self.push_service.enabled:
                self._push_records(new_records)
            
            # Save to CSV
            write_to_csv_file(new_rows, self.csv_file_path, self.headers, mode='a')
            
            logging.info(f"✅ {data_source.get_source_name()} 本次新增 {new_count} 条数据")
            logging.info(f"📊 累计已处理 {len(self.processed_ids)} 条唯一房源")

        except Exception as e:
            logging.exception(f"❌ 处理 {data_source.get_source_name()} 响应时发生错误: {e}")

    def _push_records(self, records: List[Dict[str, Any]]) -> None:
        """Push records to API"""
        try:
            if not records:
                return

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
