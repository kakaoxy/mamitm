import logging
from typing import List, Dict, Any, Set, Optional
from datetime import datetime
from interfaces import DataSource

class HouseService:
    """
    Service for processing house data, including extraction,
    normalization, deduplication, and formatting.
    """

    def __init__(self, headers: List[str]):
        self.headers = headers

    def process_houses(self, houses: List[Dict[str, Any]], data_source: DataSource, 
                      processed_ids: Set[str]) -> tuple[List[Dict[str, Any]], List[List[str]], int]:
        """
        Process a list of raw house data.
        
        Args:
            houses: List of raw house data dictionaries.
            data_source: The data source object.
            processed_ids: Set of already processed house IDs.
            
        Returns:
            A tuple containing:
            - List of new record dictionaries (for API push).
            - List of new CSV rows (for CSV saving).
            - Count of new records.
        """
        new_records = []
        new_rows = []
        new_count = 0

        for house in houses:
            # Get base detail
            base_detail = self._get_base_detail(house, data_source)
            
            # Extract ID
            house_id = self._extract_house_id(house, base_detail, data_source)
            
            if not house_id:
                logging.warning(f"⚠️  {data_source.get_source_name()} 房源缺少 ID，跳过")
                continue

            if str(house_id) in processed_ids:
                continue

            # normalize and build record
            record = self._build_record(house, base_detail, data_source, house_id)
            if not record:
                continue

            # Add to lists
            new_records.append(record)
            
            # Build CSV row from record
            row = [record.get(header, "") for header in self.headers]
            new_rows.append(row)

            # Update state
            processed_ids.add(str(house_id))
            new_count += 1

        return new_records, new_rows, new_count

    def _get_base_detail(self, house: Dict[str, Any], data_source: DataSource) -> Dict[str, Any]:
        if data_source.get_base_detail_key():
            return house.get(data_source.get_base_detail_key(), {})
        else:
            return house

    def _extract_house_id(self, house: Dict[str, Any], base_detail: Dict[str, Any], 
                         data_source: DataSource) -> Optional[str]:
        field_mapping = data_source.get_field_mapping()
        house_id_field = field_mapping.get('房源ID')
        
        if data_source.get_base_detail_key():
            house_id = base_detail.get(house_id_field) or house.get(house_id_field)
        else:
            house_id = house.get(house_id_field)
            
        return str(house_id) if house_id else None

    def _build_record(self, house: Dict[str, Any], base_detail: Dict[str, Any], 
                     data_source: DataSource, house_id: str) -> Dict[str, Any]:
        """Build a normalized record dictionary."""
        record = {}
        
        # Mandatory fields
        record["数据源"] = data_source.get_source_name()
        record["房源ID"] = str(house_id)
        record["状态"] = self._clean_value(data_source.extract_field_value(house, base_detail, "状态")) or "在售"
        record["小区名"] = self._clean_value(data_source.extract_field_value(house, base_detail, "小区名")) or ""
        
        # Room (int)
        room_val = self._clean_value(data_source.extract_field_value(house, base_detail, "室"))
        record["室"] = self._to_int(room_val)
        
        record["朝向"] = self._clean_value(data_source.extract_field_value(house, base_detail, "朝向")) or ""
        record["楼层"] = self._clean_value(data_source.extract_field_value(house, base_detail, "楼层")) or ""
        
        # Area (float)
        area_val = self._clean_value(data_source.extract_field_value(house, base_detail, "面积"))
        record["面积"] = self._to_float(area_val)
        
        # Add optional fields
        self._add_optional_fields(record, house, base_detail, data_source)
        
        # Handle status specific fields
        self._handle_status_specific_fields(record, house, base_detail, data_source)
        
        return record

    def _add_optional_fields(self, record: Dict[str, Any], house: Dict[str, Any],
                           base_detail: Dict[str, Any], data_source: DataSource) -> None:
        optional_fields = [
            "厅", "卫", "套内面积", "物业类型", "建筑年代", "建筑结构",
            "装修情况", "电梯", "产权性质", "产权年限", "上次交易", "供暖方式",
            "房源描述", "城市ID", "行政区", "商圈", "图片链接"
        ]
        
        for field in optional_fields:
            val = data_source.extract_field_value(house, base_detail, field)
            if val is not None and val != "":
                if field == "图片链接":
                    record[field] = val if isinstance(val, list) else str(val)
                elif field == "电梯":
                    record[field] = str(val).lower() in ("是", "true", "1", "yes", "有")
                elif field in ("厅", "卫", "建筑年代", "产权年限", "城市ID"):
                    record[field] = self._to_int(val)
                elif field in ("套内面积", "挂牌价", "成交价"):
                    record[field] = self._to_float(val)
                else:
                    record[field] = str(val)

    def _handle_status_specific_fields(self, record: Dict[str, Any], house: Dict[str, Any], 
                                     base_detail: Dict[str, Any], data_source: DataSource) -> None:
        status = record["状态"]
        if status == "在售":
            price = self._clean_value(data_source.extract_field_value(house, base_detail, "挂牌价"))
            if price:
                record["挂牌价"] = self._to_float(price)
            
            listed_time = self._clean_value(data_source.extract_field_value(house, base_detail, "上架时间"))
            if listed_time:
                record["上架时间"] = self._parse_date(listed_time)
                
        elif status == "成交":
            deal_price = self._clean_value(data_source.extract_field_value(house, base_detail, "成交价"))
            if deal_price:
                record["成交价"] = self._to_float(deal_price)
            
            deal_time = self._clean_value(data_source.extract_field_value(house, base_detail, "成交时间"))
            if deal_time:
                record["成交时间"] = self._parse_date(deal_time)

    def _clean_value(self, value: Any) -> Any:
        if value == "" or (isinstance(value, str) and value.lower() in ("null", "none")):
            return None
        return value

    def _to_int(self, value: Any, default: int = 0) -> int:
        try:
            return int(float(value)) if value else default
        except (ValueError, TypeError):
            return default

    def _to_float(self, value: Any, default: float = 0.0) -> float:
        try:
            return float(value) if value else default
        except (ValueError, TypeError):
            return default

    def _parse_date(self, date_str: Any) -> Optional[str]:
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
