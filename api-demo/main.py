"""最小化演示：按商圈名称和成交日期直连兔博士接口并导出 CSV。"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
AREA_LIST_URL = "https://ta.2boss.cn/estimate/customer/house/areaList"
SEARCH_URL = "https://ta.2boss.cn/rabbit/v1/deal/searchDeal"

CITY_ID = 605
CITY_NAME = "上海"

CSV_FIELDS = [
    "数据源",
    "房源ID",
    "状态",
    "小区名",
    "室",
    "楼层",
    "面积",
    "成交价",
    "成交时间",
    "房源描述",
    "城市ID",
    "行政区",
    "商圈",
]


class DemoError(RuntimeError):
    """可读的演示错误。"""


@dataclass(frozen=True)
class Area:
    district: str
    name: str
    target_id: int


@dataclass(frozen=True)
class FetchResult:
    area: Area
    target_date: date
    houses: tuple[dict[str, Any], ...]
    pages_read: int
    raw_rows: int
    duplicate_target_rows: int


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise DemoError(f"缺少环境变量 {name}；请参考 .env.example 配置本地 .env")
    return value


def parse_deal_date(raw: Any) -> date:
    if not isinstance(raw, str) or not raw.strip():
        raise DemoError(f"成交日期为空或格式异常: {raw!r}")
    try:
        return datetime.strptime(raw.strip(), "%Y.%m.%d").date()
    except ValueError as exc:
        raise DemoError(f"无法解析成交日期: {raw!r}") from exc


def parse_price(value: Any) -> float:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise DemoError(f"无法解析成交价: {value!r}") from exc
    if number <= 0:
        raise DemoError(f"成交价必须大于 0: {value!r}")
    return number


def calculate_area(house: Mapping[str, Any]) -> float | str:
    """优先用总价 / 签约单价计算面积，与现有网签解析口径保持一致。"""
    price = parse_price(house.get("contractRealPrice"))
    for key in ("dealTag", "evalTag"):
        tag = house.get(key)
        if not isinstance(tag, Mapping):
            continue
        unit_price = tag.get("dealOrEvalSinPrice")
        if unit_price in (None, ""):
            continue
        try:
            unit = float(str(unit_price))
        except (TypeError, ValueError):
            continue
        if unit > 0:
            return float(f"{price * 10000 / unit:.2f}")

    fallback = house.get("bargainArea")
    try:
        return float(str(fallback).strip())
    except (TypeError, ValueError):
        return str(fallback or "")


def split_district_plate(value: Any) -> tuple[str, str]:
    """把“长宁-北新泾”拆成行政区“长宁区”和商圈“北新泾”。"""
    if not isinstance(value, str) or "-" not in value:
        return "", ""
    district, plate = value.split("-", 1)
    district = district.strip()
    if district and not district.endswith("区"):
        district += "区"
    return district, plate.strip()


def build_description(house: Mapping[str, Any]) -> str:
    parts: list[str] = []
    building = str(house.get("building") or "").strip()
    agent = str(house.get("agentName") or "").strip()
    if building:
        parts.append(f"楼栋号: {building}")
    if agent:
        parts.append(f"中介公司: {agent}")
    return " | ".join(parts)


def to_csv_row(house: Mapping[str, Any], target_date: date) -> dict[str, Any]:
    district, plate = split_district_plate(house.get("districtPlateName"))
    room = str(house.get("roomInfo") or "").strip()
    room_number: int | str = int(room) if room.isdigit() else room
    return {
        "数据源": "网签",
        "房源ID": str(house["bargainId"]),
        "状态": "成交",
        "小区名": str(house.get("houseName") or "").strip(),
        "室": room_number,
        "楼层": str(house.get("floorTag") or "").strip(),
        "面积": calculate_area(house),
        "成交价": parse_price(house.get("contractRealPrice")),
        "成交时间": f"{target_date.isoformat()}T00:00:00",
        "房源描述": build_description(house),
        "城市ID": int(house.get("cityId") or CITY_ID),
        "行政区": district,
        "商圈": plate,
    }


class RabbitClient:
    def __init__(self, *, page_size: int = 30, max_pages: int = 200, timeout: int = 20):
        if not 1 <= page_size <= 50:
            raise DemoError("--page-size 取值应为 1..50（本演示默认使用 App 实测的 30）")
        if max_pages < 1:
            raise DemoError("--max-pages 必须大于 0")
        self.page_size = page_size
        self.max_pages = max_pages
        self.timeout = timeout
        self.session = requests.Session()
        self.session.trust_env = False  # 直连，不经过模拟器或现有 mitmproxy
        self.session.headers.update(
            {
                "TBSAccessToken": required_env("RABBIT_TBS_TOKEN"),
                "clientId": required_env("RABBIT_CLIENT_ID"),
                "customerId": required_env("RABBIT_CUSTOMER_ID"),
                "appId": os.getenv("RABBIT_APP_ID", "2"),
                "currentVersion": os.getenv("RABBIT_APP_VERSION", "12.11.29"),
                "apiVersion": "1",
                "appCode": "1",
                "clientType": "CONSUMER",
                "User-Agent": "okhttp/3.11.0",
            }
        )

    def _get_body(self, url: str, params: Mapping[str, Any]) -> dict[str, Any]:
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise DemoError(f"请求接口失败: {exc}") from exc
        except ValueError as exc:
            raise DemoError("接口未返回合法 JSON") from exc

        if payload.get("resultCode") != 0:
            raise DemoError(
                f"接口返回失败: resultCode={payload.get('resultCode')!r}, "
                f"errMsg={payload.get('errMsg')!r}"
            )
        body = payload.get("body")
        if not isinstance(body, dict):
            raise DemoError("接口响应缺少 body 对象")
        return body

    def resolve_area(self, area_name: str) -> Area:
        body = self._get_body(
            AREA_LIST_URL,
            {"cityId": CITY_ID, "withUnlimitedPlateOption": "true"},
        )
        matches: list[Area] = []
        for district in body.get("district") or []:
            district_name = str(district.get("name") or "").strip()
            for child in district.get("children") or []:
                target_id = child.get("id")
                if (
                    isinstance(target_id, int)
                    and target_id > 0
                    and str(child.get("name") or "").strip() == area_name
                ):
                    matches.append(Area(district_name, area_name, target_id))

        if not matches:
            raise DemoError(f"上海商圈列表中未找到“{area_name}”")
        if len(matches) > 1:
            options = "、".join(f"{m.district}-{m.name}" for m in matches)
            raise DemoError(f"商圈“{area_name}”不唯一，请先消除歧义: {options}")
        return matches[0]

    def fetch_for_date(self, area_name: str, target_date: date) -> FetchResult:
        area = self.resolve_area(area_name)
        hits: dict[str, dict[str, Any]] = {}
        raw_rows = 0
        duplicates = 0
        pages_read = 0

        # 列表按成交日期倒序返回；同一天的记录可能横跨相邻两页。
        for page in range(1, self.max_pages + 1):
            body = self._get_body(
                SEARCH_URL,
                {
                    "isFirst": 2,
                    "pubBySuperior": 0,
                    "pageSize": self.page_size,
                    "city": CITY_NAME,
                    "targetId": area.target_id,
                    "geoType": "baidu",
                    "page": page,
                    "lat": 39.922705,
                    "type": 2,
                    "lng": 116.416632,
                    "tabType": 1,
                    "cityId": CITY_ID,
                },
            )
            pages_read = page
            if body.get("hasPermission") is not True:
                raise DemoError(
                    f"第 {page} 页 hasPermission={body.get('hasPermission')!r}，"
                    "当前会话不能返回完整数据；请更新本地登录态"
                )

            houses = body.get("houseList") or []
            if not houses:
                return FetchResult(area, target_date, tuple(hits.values()), pages_read, raw_rows, duplicates)

            raw_rows += len(houses)
            page_dates: list[date] = []
            for house in houses:
                deal_date = parse_deal_date(house.get("dealTime"))
                page_dates.append(deal_date)
                price = house.get("contractRealPrice")
                area_raw = house.get("bargainArea")
                if "*" in str(price or "") or "*" in str(area_raw or ""):
                    raise DemoError("接口返回了打码的价格或面积，已停止，未写入 CSV")
                if deal_date != target_date or not price or not house.get("bargainId"):
                    continue
                deal_id = str(house["bargainId"])
                if deal_id in hits:
                    duplicates += 1
                    continue
                hits[deal_id] = house

            # 整页最小日期已早于目标日，才可确认后续页不会再有目标日记录。
            if min(page_dates) < target_date:
                return FetchResult(area, target_date, tuple(hits.values()), pages_read, raw_rows, duplicates)

        raise DemoError(
            f"读取 {self.max_pages} 页后仍未越过目标日期，不能确认结果完整；"
            "可调大 --max-pages 后重试"
        )


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def cli_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("日期格式应为 YYYY-MM-DD") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="按上海商圈名称和成交日期直连接口，导出最小成交明细 CSV")
    parser.add_argument("--area", default="北新泾", help="上海商圈名称（默认：北新泾）")
    parser.add_argument("--date", required=True, type=cli_date, help="目标成交日期，格式 YYYY-MM-DD")
    parser.add_argument("--page-size", type=int, default=30, help="每页条数（默认：30）")
    parser.add_argument("--max-pages", type=int, default=200, help="最大翻页保护（默认：200）")
    parser.add_argument("--output", type=Path, help="输出 CSV 路径（默认：output/商圈_日期.csv）")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    load_dotenv(BASE_DIR / ".env")
    args = build_parser().parse_args(argv)
    try:
        client = RabbitClient(page_size=args.page_size, max_pages=args.max_pages)
        result = client.fetch_for_date(args.area, args.date)
        rows = [to_csv_row(house, result.target_date) for house in result.houses]
        safe_area = re.sub(r'[\\/:*?"<>|]', "_", args.area)
        output = args.output or BASE_DIR / "output" / f"{safe_area}_{args.date.isoformat()}.csv"
        write_csv(output, rows)
    except DemoError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    print(f"商圈：{result.area.district}-{result.area.name}（targetId={result.area.target_id}）")
    print(f"日期：{result.target_date.isoformat()}")
    print(f"扫描：{result.pages_read} 页，返回 {result.raw_rows} 条，目标日期唯一记录 {len(rows)} 条")
    if result.duplicate_target_rows:
        print(f"目标日期跨页重复：{result.duplicate_target_rows} 条，已按房源 ID 去重")
    print(f"CSV：{output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
