# main.py
from dotenv import load_dotenv
load_dotenv()

import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from mitmproxy import http
from data_source_manager import DataSourceManager
from utils import DEFAULT_HEADERS, BoundedSet, BufferedCsvWriter
from pusher.data_push_service import DataPushService
from pusher.async_push_worker import AsyncPushWorker
from services.house_service import HouseService

logger = logging.getLogger(__name__)


class MultiChannelHouseDataAddon:
    def __init__(self):
        self.csv_file_path: str = ""
        self.headers = DEFAULT_HEADERS
        self.processed_ids = BoundedSet()
        self.data_source_manager = DataSourceManager()
        self.push_service: Optional[DataPushService] = None
        self.push_worker: Optional[AsyncPushWorker] = None
        self.house_service = HouseService(self.headers)
        self.csv_writer: Optional[BufferedCsvWriter] = None
        self._options = None
        self._initialized = False

    def load(self, loader):
        """mitmproxy 标准 addon 加载钩子"""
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

    def configure(self, options, updated):
        """mitmproxy 标准 addon 配置钩子，保存当前上下文的 options"""
        self._options = options

    def _ensure_initialized(self):
        """延迟初始化，从 mitmproxy options 获取配置"""
        if self._initialized:
            return
        options = self._options
        self.csv_file_path = options.csv_file
        self.headers = DEFAULT_HEADERS
        enable_push = options.enable_push
        api_url = options.api_url if options.api_url else None
        self.push_service = DataPushService(api_url=api_url, enabled=enable_push)
        self.push_worker = AsyncPushWorker(self.push_service)
        if enable_push:
            self.push_worker.start()
        self.house_service = HouseService(self.headers)
        self.csv_writer = BufferedCsvWriter(self.csv_file_path, self.headers)
        self._initialized = True

        logger.info(f"✅ 多渠道房源数据抓取插件已启动")
        logger.info(f"📁 数据将保存至: {self.csv_file_path}")
        logger.info(f"🎯 支持数据源: {', '.join(self.data_source_manager.get_all_source_names())}")
        logger.info(f"📊 去重规则: 基于房源ID全局去重")
        logger.info(f"📤 API推送: {'启用' if enable_push else '禁用'}")
        if enable_push:
            logger.info(f"🌐 API地址: {api_url or '默认'}")
            logger.info(f"📦 推送策略: 抓取后实时推送（不依赖CSV）")

    def _parse_response_data(self, flow: http.HTTPFlow, data_source) -> List[Dict[str, Any]]:
        try:
            content_type = flow.response.headers.get('Content-Type', '')
            if 'application/json' not in content_type.lower():
                return []

            content = flow.response.content.decode('utf-8')
            data = __import__('json').loads(content)

            houses = data_source.extract_houses(data)
            if houses:
                logger.info(f"📦 从 {data_source.get_source_name()} 本次响应中提取到 {len(houses)} 条房源数据")
            return houses

        except Exception as e:
            logger.error(f"❌ 解析 {data_source.get_source_name()} 响应数据失败: {e}")
            return []

    def response(self, flow: http.HTTPFlow) -> None:
        self._ensure_initialized()
        data_source = self.data_source_manager.get_data_source_by_path(flow.request.path)
        if not data_source:
            return

        try:
            logger.info(f"🎯 捕获到 {data_source.get_source_name()} 搜索请求: {flow.request.url}")
            houses = self._parse_response_data(flow, data_source)
            if not houses:
                return

            # Process houses using HouseService
            new_records, new_rows, new_count = self.house_service.process_houses(
                houses, data_source, self.processed_ids
            )

            if not new_records:
                logger.info(f"⚠️  {len(houses)} 条数据均已存在，无新增")
                return

            logger.info(f"📦 新房源 {len(new_records)} 条，准备推送和保存...")
            
            # Push to API (async)
            if self.push_service.enabled:
                self.push_worker.enqueue(new_records)
            
            # Save to CSV (buffered)
            self.csv_writer.write(new_rows)
            
            logger.info(f"✅ {data_source.get_source_name()} 本次新增 {new_count} 条数据")
            logger.info(f"📊 累计已处理 {len(self.processed_ids)} 条唯一房源")

        except Exception as e:
            logger.exception(f"❌ 处理 {data_source.get_source_name()} 响应时发生错误: {e}")

    def done(self) -> None:
        """mitmproxy addon 卸载时调用，优雅关闭推送工作线程和 CSV 写入器"""
        if self._initialized:
            self.csv_writer.close()
            self.push_worker.shutdown()


addons = [MultiChannelHouseDataAddon()]
