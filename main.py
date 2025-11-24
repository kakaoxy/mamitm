import json
import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Set
from mitmproxy import http

# ==================== 配置与常量 ====================
DEFAULT_HEADERS = [
    '数据源', '房源ID', '状态', '小区名', '室', '厅', '卫', '朝向',
    '楼层', '面积', '套内面积', '挂牌价', '上架时间', '成交价',
    '成交时间', '物业类型', '建筑年代', '建筑结构', '装修情况',
    '电梯', '产权性质', '产权年限', '上次交易', '供暖方式',
    '房源描述', '城市ID', '行政区', '商圈'
]

DEFAULT_FIELD_MAPPING = {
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

BASE_DETAIL_KEY = "BaseDetail"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


# ==================== 异常定义 ====================
class DataConversionError(Exception):
    """数据转换异常"""
    pass


# ==================== 数据提取工具函数 ====================
def extract_field_value(house: Dict, base_detail: Dict, header: str,
                       field_mapping: Dict[str, str]) -> str:
    """提取单个字段值，返回字符串格式"""
    if header == '数据源':
        return "我爱我家"

    if header == '状态':
        return "在售"

    if header == '楼层':
        return format_floor(
            base_detail.get('buildingfloor'),
            base_detail.get('houseallfloor'),
            base_detail.get('floorStr')
        )
    
    if header == '上架时间':  # ←←← 新增特殊处理
        field_name = field_mapping.get(header)
        value = base_detail.get(field_name)
        if value is None:
            value = house.get(field_name)
        if value not in (None, ""):
            try:
                # 假设是毫秒时间戳（字符串或数字）
                timestamp_ms = int(value)
                dt = datetime.fromtimestamp(timestamp_ms / 1000)
                return dt.strftime('%Y-%m-%d')
            except (ValueError, TypeError, OSError):
                logging.warning(f"⚠️ 上架时间时间戳解析失败: {value}")
                return ""
        return ""
    
    # ====== 新增：电梯字段处理 ======
    if header == '电梯':
        field_name = field_mapping.get(header)
        value = base_detail.get(field_name)
        if value is None:
            value = house.get(field_name, "")
        
        # 标准化判断：哪些值代表“有”
        if str(value).strip() in {"有", "是", "1", "true", "True", "TRUE", "Y", "y"}:
            return "TRUE"
        elif str(value).strip() in {"无", "否", "0", "false", "False", "FALSE", "N", "n", ""}:
            return "FALSE"
        else:
            # 如果遇到未知值，可选择记录警告并默认为 FALSE 或保留原值
            logging.warning(f"⚠️ 电梯字段出现未知值: '{value}'，默认设为 FALSE")
            return "FALSE"
        

    # if header == '抓取时间':
    #     return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    if header in field_mapping:
        field_name = field_mapping[header]
        # 优先从 BaseDetail 获取，其次从根节点
        value = base_detail.get(field_name)
        if value is None:
            value = house.get(field_name, "")
        return str(value) if value not in (None, "") else ""

    # 其他未映射字段留空
    return ""


def format_floor(building_floor: Optional[str], total_floor: Optional[str],
                floor_str: Optional[str]) -> str:
    """格式化楼层信息，优先级: building_floor/total_floor > floor_str"""
    try:
        bf = int(building_floor) if building_floor else None
        tf = int(total_floor) if total_floor else None
        if bf is not None and tf is not None:
            return f"{bf}/{tf}"
    except (ValueError, TypeError):
        pass
    return floor_str or ""


def transform_house_records(houses: List[Dict[str, Any]],
                           headers: List[str],
                           field_mapping: Dict[str, str],
                           processed_ids: Set[str]) -> tuple[List[List[str]], int]:
    """
    转换房源数据为CSV行格式，并基于housesid全局去重
    """
    new_rows = []
    new_count = 0

    for house in houses:
        base_detail = house.get(BASE_DETAIL_KEY, {})
        house_id = base_detail.get('housesid') or house.get('housesid')

        if not house_id:
            logging.warning("⚠️  房源缺少 ID，跳过")
            continue

        if house_id in processed_ids:
            logging.debug(f"房源ID {house_id} 已存在，跳过")
            continue

        record = {
            header: extract_field_value(house, base_detail, header, field_mapping)
            for header in headers
        }
        row = [record[header] for header in headers]
        new_rows.append(row)

        processed_ids.add(house_id)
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


# ==================== JSON 解析逻辑 ====================
def extract_houses_from_response(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    从新的JSON响应结构中提取二手房源列表
    路径: data -> moduleList -> moduleType=="2" -> secondList
    """
    module_list = data.get("data", {}).get("moduleList", [])
    for module in module_list:
        if str(module.get("moduleType")) == "2":
            return module.get("secondList", [])
    return []


# ==================== mitmproxy插件核心类 ====================
class HouseDataAddon:
    def __init__(self, csv_file_path: str = None,
                 headers: List[str] = None,
                 field_mapping: Dict[str, str] = None):
        self.csv_file_path = csv_file_path or f"house_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        self.headers = headers or DEFAULT_HEADERS
        self.field_mapping = field_mapping or DEFAULT_FIELD_MAPPING
        self.processed_ids: Set[str] = set()
        self._init_csv_file()

        logging.info(f"✅ 房源数据抓取插件已启动")
        logging.info(f"📁 数据将保存至: {self.csv_file_path}")
        logging.info(f"🎯 去重规则: 基于房源ID(housesid)全局去重")

    def _init_csv_file(self) -> None:
        try:
            write_to_csv_file([], self.csv_file_path, self.headers, mode='w')
        except DataConversionError as e:
            logging.error(f"CSV文件初始化失败: {e}")
            raise

    def _parse_response_data(self, flow: http.HTTPFlow) -> List[Dict[str, Any]]:
        try:
            content_type = flow.response.headers.get('Content-Type', '')
            if 'application/json' not in content_type.lower():
                return []

            content = flow.response.content.decode('utf-8')
            data = json.loads(content)

            if data.get("status") != "200":
                logging.warning(f"API 返回非成功状态: {data.get('msg', 'Unknown')}")
                return []

            houses = extract_houses_from_response(data)
            if houses:
                logging.info(f"📦 从本次响应中提取到 {len(houses)} 条房源数据")
            return houses

        except Exception as e:
            logging.error(f"❌ 解析响应数据失败: {e}")
            return []

    def response(self, flow: http.HTTPFlow) -> None:
        # ✅ 更新目标路径
        target_path = "/appapi/v2/search/outcome"
        if flow.request.method != "POST" or target_path not in flow.request.url:
            return

        try:
            logging.info(f"🎯 捕获到搜索请求: {flow.request.url}")
            houses = self._parse_response_data(flow)
            if not houses:
                return

            rows, new_count = transform_house_records(
                houses,
                self.headers,
                self.field_mapping,
                self.processed_ids
            )

            if new_count == 0:
                logging.info(f"⚠️  {len(houses)} 条数据均已存在，无新增")
                return

            write_to_csv_file(rows, self.csv_file_path, self.headers, mode='a')
            logging.info(f"✅ 本次新增 {new_count} 条数据")
            logging.info(f"📊 累计已处理 {len(self.processed_ids)} 条唯一房源")

        except Exception as e:
            logging.exception(f"❌ 处理响应时发生错误: {e}")


# ==================== mitmproxy入口 ====================
def load(loader):
    loader.add_option(
        name="csv_file",
        typespec=str,
        default=f"house_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        help="输出的CSV文件名",
    )


_addon_instance = None


def response(flow: http.HTTPFlow):
    global _addon_instance
    if _addon_instance is None:
        from mitmproxy.ctx import options
        _addon_instance = HouseDataAddon(csv_file_path=options.csv_file)
    _addon_instance.response(flow)