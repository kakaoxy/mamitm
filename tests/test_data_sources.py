import sys
import os
import unittest

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sources.beike import BeikeDataSource
from sources.woaiwojia import WoaiwojiaDataSource
from sources.pacific import PacificDataSource


class TestBeikeDataSource(unittest.TestCase):

    def setUp(self):
        self.source = BeikeDataSource()

    def test_get_source_name(self):
        self.assertEqual(self.source.get_source_name(), "贝壳")

    def test_extract_houses(self):
        data = {
            "data": {
                "list": [
                    {"house_code": "101", "resblock_name": "小区A"},
                    {"house_code": "102", "resblock_name": "小区B"},
                ]
            }
        }
        houses = self.source.extract_houses(data)
        self.assertEqual(len(houses), 2)
        self.assertEqual(houses[0]["house_code"], "101")

    def test_extract_houses_empty(self):
        data = {"data": {}}
        houses = self.source.extract_houses(data)
        self.assertEqual(houses, [])

    def test_extract_houses_invalid_type(self):
        data = {"data": {"list": "not_a_list"}}
        houses = self.source.extract_houses(data)
        self.assertEqual(houses, [])

    def test_get_target_paths(self):
        paths = self.source.get_target_paths()
        self.assertIsInstance(paths, list)
        self.assertIn("/es/ershou-xcx/ershoufang/search", paths)

    def test_get_field_mapping(self):
        mapping = self.source.get_field_mapping()
        self.assertIsInstance(mapping, dict)
        self.assertEqual(mapping["房源ID"], "house_code")

    # --- extract_field_value tests ---

    def test_extract_field_value_source_name(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '数据源'), "贝壳")

    def test_extract_field_value_status(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '状态'), "在售")

    def test_extract_field_value_bathroom(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '卫'), "1")

    def test_extract_field_value_house_id(self):
        house = {"house_code": "BK001"}
        self.assertEqual(self.source.extract_field_value(house, house, '房源ID'), "BK001")

    def test_extract_field_value_community(self):
        house = {"resblock_name": "阳光小区"}
        self.assertEqual(self.source.extract_field_value(house, house, '小区名'), "阳光小区")

    def test_extract_field_value_bedroom(self):
        house = {"frame_bedroom_num": 3}
        self.assertEqual(self.source.extract_field_value(house, house, '室'), "3")

    def test_extract_field_value_livingroom(self):
        house = {"frame_hall_num": 2}
        self.assertEqual(self.source.extract_field_value(house, house, '厅'), "2")

    def test_extract_field_value_orientation(self):
        house = {"orientation": "南"}
        self.assertEqual(self.source.extract_field_value(house, house, '朝向'), "南")

    def test_extract_field_value_area(self):
        house = {"house_area": "89.5"}
        self.assertEqual(self.source.extract_field_value(house, house, '面积'), "89.5")

    def test_extract_field_value_price(self):
        house = {"list_price": "500"}
        self.assertEqual(self.source.extract_field_value(house, house, '挂牌价'), "500")

    def test_extract_field_value_list_time(self):
        house = {"list_time": "2025.10.08"}
        self.assertEqual(self.source.extract_field_value(house, house, '上架时间'), "2025.10.08")

    def test_extract_field_value_list_time_empty(self):
        house = {"list_time": None}
        self.assertEqual(self.source.extract_field_value(house, house, '上架时间'), "")

    def test_extract_field_value_property_type(self):
        house = {"house_type": "住宅"}
        self.assertEqual(self.source.extract_field_value(house, house, '物业类型'), "住宅")

    def test_extract_field_value_building_structure(self):
        house = {"explainInfos": {"building_type": {"title": "钢混"}}}
        self.assertEqual(self.source.extract_field_value(house, house, '建筑结构'), "钢混")

    def test_extract_field_value_description(self):
        house = {"title": "精装修好房"}
        self.assertEqual(self.source.extract_field_value(house, house, '房源描述'), "精装修好房")

    def test_extract_field_value_district(self):
        house = {"district_name": "朝阳区"}
        self.assertEqual(self.source.extract_field_value(house, house, '行政区'), "朝阳区")

    def test_extract_field_value_business_district(self):
        house = {"businessDistrict": "望京"}
        self.assertEqual(self.source.extract_field_value(house, house, '商圈'), "望京")

    def test_extract_field_value_pictures(self):
        house = {"picture_uri_list": ["http://img1.jpg", "http://img2.jpg"]}
        result = self.source.extract_field_value(house, house, '图片链接')
        self.assertEqual(result, ["http://img1.jpg", "http://img2.jpg"])

    def test_extract_field_value_pictures_empty(self):
        house = {"picture_uri_list": []}
        self.assertEqual(self.source.extract_field_value(house, house, '图片链接'), "")

    def test_extract_field_value_floor(self):
        house = {"floor_level": 5, "floor_total": 18}
        self.assertEqual(self.source.extract_field_value(house, house, '楼层'), "5/18")

    def test_extract_field_value_floor_missing(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, house, '楼层'), "")

    def test_extract_field_value_unknown_header(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, house, '未知字段'), "")

    def test_extract_field_value_none_value(self):
        house = {"resblock_name": None}
        self.assertEqual(self.source.extract_field_value(house, house, '小区名'), "")


class TestWoaiwojiaDataSource(unittest.TestCase):

    def setUp(self):
        self.source = WoaiwojiaDataSource()

    def test_get_source_name(self):
        self.assertEqual(self.source.get_source_name(), "我爱我家")

    def test_extract_houses(self):
        data = {
            "data": {
                "moduleList": [
                    {"moduleType": 1, "secondList": []},
                    {"moduleType": 2, "secondList": [
                        {"housesid": "201", "communityname": "小区C"},
                        {"housesid": "202", "communityname": "小区D"},
                    ]},
                ]
            }
        }
        houses = self.source.extract_houses(data)
        self.assertEqual(len(houses), 2)
        self.assertEqual(houses[0]["housesid"], "201")

    def test_extract_houses_no_module_type_2(self):
        data = {
            "data": {
                "moduleList": [
                    {"moduleType": 1, "secondList": []},
                ]
            }
        }
        houses = self.source.extract_houses(data)
        self.assertEqual(houses, [])

    def test_extract_houses_empty(self):
        data = {"data": {}}
        houses = self.source.extract_houses(data)
        self.assertEqual(houses, [])

    def test_get_target_paths(self):
        paths = self.source.get_target_paths()
        self.assertIsInstance(paths, list)
        self.assertIn("/appapi/v2/search/outcome", paths)

    def test_get_field_mapping(self):
        mapping = self.source.get_field_mapping()
        self.assertIsInstance(mapping, dict)
        self.assertEqual(mapping["房源ID"], "housesid")

    # --- extract_field_value tests ---

    def test_extract_field_value_source_name(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '数据源'), "我爱我家")

    def test_extract_field_value_status(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '状态'), "在售")

    def test_extract_field_value_floor(self):
        base_detail = {"buildingfloor": "5", "houseallfloor": "18", "floorStr": "中楼层/18层"}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '楼层')
        self.assertEqual(result, "5/18")

    def test_extract_field_value_floor_with_floor_str_only(self):
        base_detail = {"floorStr": "低楼层/6层"}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '楼层')
        self.assertEqual(result, "低楼层/6层")

    def test_extract_field_value_list_time(self):
        base_detail = {"firstuptime": "1728316800000"}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '上架时间')
        self.assertNotEqual(result, "")

    def test_extract_field_value_list_time_from_house(self):
        base_detail = {}
        house = {"firstuptime": "1728316800000"}
        result = self.source.extract_field_value(house, base_detail, '上架时间')
        self.assertNotEqual(result, "")

    def test_extract_field_value_elevator(self):
        base_detail = {"elevatornum": "有"}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '电梯')
        self.assertEqual(result, "TRUE")

    def test_extract_field_value_elevator_from_house(self):
        base_detail = {}
        house = {"elevatornum": "无"}
        result = self.source.extract_field_value(house, base_detail, '电梯')
        self.assertEqual(result, "FALSE")

    def test_extract_field_value_mapped_field_from_base_detail(self):
        base_detail = {"communityname": "阳光花园"}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '小区名')
        self.assertEqual(result, "阳光花园")

    def test_extract_field_value_mapped_field_from_house_fallback(self):
        base_detail = {}
        house = {"communityname": "阳光花园"}
        result = self.source.extract_field_value(house, base_detail, '小区名')
        self.assertEqual(result, "阳光花园")

    def test_extract_field_value_mapped_field_empty(self):
        base_detail = {}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '小区名')
        self.assertEqual(result, "")

    def test_extract_field_value_pictures(self):
        base_detail = {"imgs": ["http://img1.jpg", "http://img2.jpg"]}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '图片链接')
        self.assertEqual(result, ["http://img1.jpg", "http://img2.jpg"])

    def test_extract_field_value_pictures_empty(self):
        base_detail = {"imgs": []}
        house = {}
        result = self.source.extract_field_value(house, base_detail, '图片链接')
        self.assertEqual(result, "")

    def test_extract_field_value_unknown_header(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '未知字段'), "")


class TestPacificDataSource(unittest.TestCase):

    def setUp(self):
        self.source = PacificDataSource()

    def test_get_source_name(self):
        self.assertEqual(self.source.get_source_name(), "太平洋")

    def test_extract_houses_house_list(self):
        data = {
            "data": {
                "house_list": [
                    {"house_id": "301", "community": "小区E"},
                    {"house_id": "302", "community": "小区F"},
                ]
            }
        }
        houses = self.source.extract_houses(data)
        self.assertEqual(len(houses), 2)
        self.assertEqual(houses[0]["house_id"], "301")

    def test_extract_houses_list_fallback(self):
        data = {
            "data": {
                "list": [
                    {"house_id": "303"},
                ]
            }
        }
        houses = self.source.extract_houses(data)
        self.assertEqual(len(houses), 1)

    def test_extract_houses_empty(self):
        data = {"data": {}}
        houses = self.source.extract_houses(data)
        self.assertEqual(houses, [])

    def test_get_target_paths(self):
        paths = self.source.get_target_paths()
        self.assertIsInstance(paths, list)
        self.assertIn("/api/house/search", paths)

    def test_get_field_mapping(self):
        mapping = self.source.get_field_mapping()
        self.assertIsInstance(mapping, dict)
        self.assertEqual(mapping["房源ID"], "house_id")

    # --- extract_field_value tests ---

    def test_extract_field_value_source_name(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '数据源'), "太平洋")

    def test_extract_field_value_status(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '状态'), "在售")

    def test_extract_field_value_house_id(self):
        house = {"house_id": "P001"}
        self.assertEqual(self.source.extract_field_value(house, {}, '房源ID'), "P001")

    def test_extract_field_value_house_id_alt_field(self):
        house = {"id": "P002"}
        self.assertEqual(self.source.extract_field_value(house, {}, '房源ID'), "P002")

    def test_extract_field_value_house_id_houseId(self):
        house = {"houseId": "P003"}
        self.assertEqual(self.source.extract_field_value(house, {}, '房源ID'), "P003")

    def test_extract_field_value_community(self):
        house = {"community": "太平洋花园"}
        self.assertEqual(self.source.extract_field_value(house, {}, '小区名'), "太平洋花园")

    def test_extract_field_value_community_alt(self):
        house = {"community_name": "太平洋花园2"}
        self.assertEqual(self.source.extract_field_value(house, {}, '小区名'), "太平洋花园2")

    def test_extract_field_value_bedroom(self):
        house = {"bedroom_num": 3}
        self.assertEqual(self.source.extract_field_value(house, {}, '室'), "3")

    def test_extract_field_value_bedroom_alt(self):
        house = {"bedroom": 2}
        self.assertEqual(self.source.extract_field_value(house, {}, '室'), "2")

    def test_extract_field_value_livingroom(self):
        house = {"livingroom_num": 1}
        self.assertEqual(self.source.extract_field_value(house, {}, '厅'), "1")

    def test_extract_field_value_bathroom(self):
        house = {"bathroom_num": 1}
        self.assertEqual(self.source.extract_field_value(house, {}, '卫'), "1")

    def test_extract_field_value_direction(self):
        house = {"direction": "南北"}
        self.assertEqual(self.source.extract_field_value(house, {}, '朝向'), "南北")

    def test_extract_field_value_area(self):
        house = {"area_size": "95.6"}
        self.assertEqual(self.source.extract_field_value(house, {}, '面积'), "95.6")

    def test_extract_field_value_area_alt(self):
        house = {"area": "80.5"}
        self.assertEqual(self.source.extract_field_value(house, {}, '面积'), "80.5")

    def test_extract_field_value_price(self):
        house = {"price": "600"}
        self.assertEqual(self.source.extract_field_value(house, {}, '挂牌价'), "600")

    def test_extract_field_value_publish_date(self):
        house = {"publish_date": "1728316800000"}
        result = self.source.extract_field_value(house, {}, '上架时间')
        self.assertNotEqual(result, "")

    def test_extract_field_value_publish_date_alt(self):
        house = {"publish_time": "1728316800000"}
        result = self.source.extract_field_value(house, {}, '上架时间')
        self.assertNotEqual(result, "")

    def test_extract_field_value_elevator(self):
        house = {"elevator": "有"}
        self.assertEqual(self.source.extract_field_value(house, {}, '电梯'), "TRUE")

    def test_extract_field_value_elevator_alt(self):
        house = {"has_elevator": "1"}
        self.assertEqual(self.source.extract_field_value(house, {}, '电梯'), "TRUE")

    def test_extract_field_value_floor(self):
        house = {"floor_no": "5", "total_floor_num": "18"}
        result = self.source.extract_field_value(house, {}, '楼层')
        self.assertEqual(result, "5/18")

    def test_extract_field_value_floor_alt_fields(self):
        house = {"current_floor": "3", "total_floor": "12"}
        result = self.source.extract_field_value(house, {}, '楼层')
        self.assertEqual(result, "3/12")

    def test_extract_field_value_floor_with_desc_and_numbers(self):
        # When building_floor and total_floor exist, floor_desc is used as floor_str fallback
        house = {"floor_no": "5", "total_floor_num": "18", "floor_desc": "中楼层"}
        result = self.source.extract_field_value(house, {}, '楼层')
        # format_floor prioritizes building_floor/total_floor over floor_str
        self.assertEqual(result, "5/18")

    def test_extract_field_value_floor_no_numbers(self):
        # When no building_floor/total_floor, floor_str ends up empty due to operator precedence
        house = {"floor_desc": "中楼层"}
        result = self.source.extract_field_value(house, {}, '楼层')
        self.assertEqual(result, "")

    def test_extract_field_value_from_base_detail(self):
        base_detail = {"house_id": "BD001"}
        house = {}
        self.assertEqual(self.source.extract_field_value(house, base_detail, '房源ID'), "BD001")

    def test_extract_field_value_unknown_header(self):
        house = {}
        self.assertEqual(self.source.extract_field_value(house, {}, '未知字段'), "")

    def test_extract_field_value_empty_value(self):
        house = {"house_id": ""}
        self.assertEqual(self.source.extract_field_value(house, {}, '房源ID'), "")


if __name__ == "__main__":
    unittest.main()
