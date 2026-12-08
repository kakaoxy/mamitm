import sys
import os
import unittest
import tempfile
from unittest.mock import patch, MagicMock

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pusher.data_push_service import DataPushService
from pusher.push_result import PushResult


class TestDataPushServiceDisabled(unittest.TestCase):

    def test_push_records_disabled(self):
        service = DataPushService(api_url="http://localhost:8000/api", enabled=False)
        result = service.push_records([{"房源ID": "1"}])
        self.assertIsNone(result)

    def test_push_from_csv_disabled(self):
        service = DataPushService(api_url="http://localhost:8000/api", enabled=False)
        result = service.push_from_csv("some_file.csv")
        self.assertIsNone(result)


class TestDataPushServiceEmpty(unittest.TestCase):

    def test_push_records_empty(self):
        service = DataPushService(api_url="http://localhost:8000/api", enabled=True)
        result = service.push_records([])
        self.assertIsNone(result)


class TestDataPushServiceBatchSplitting(unittest.TestCase):

    @patch('pusher.data_push_service.ApiPusher')
    def test_push_in_batches(self, MockApiPusher):
        mock_pusher_instance = MagicMock()
        mock_pusher_instance.push_batch.return_value = PushResult(2, 2, 0, [])
        MockApiPusher.return_value = mock_pusher_instance

        service = DataPushService(api_url="http://localhost:8000/api", enabled=True)
        service.batch_size = 2

        records = [
            {"房源ID": "1", "状态": "在售", "面积": 60.0, "挂牌价": 400.0},
            {"房源ID": "2", "状态": "在售", "面积": 60.0, "挂牌价": 400.0},
            {"房源ID": "3", "状态": "在售", "面积": 60.0, "挂牌价": 400.0},
            {"房源ID": "4", "状态": "在售", "面积": 60.0, "挂牌价": 400.0},
            {"房源ID": "5", "状态": "在售", "面积": 60.0, "挂牌价": 400.0},
        ]
        result = service.push_records(records)

        self.assertIsNotNone(result)
        # batch_size=2, 5条记录应分为3批
        self.assertEqual(mock_pusher_instance.push_batch.call_count, 3)
        # 验证每批的大小
        calls = mock_pusher_instance.push_batch.call_args_list
        self.assertEqual(len(calls[0][0][0]), 2)
        self.assertEqual(len(calls[1][0][0]), 2)
        self.assertEqual(len(calls[2][0][0]), 1)


class TestDataPushServiceConvertCsvRow(unittest.TestCase):

    def setUp(self):
        with patch('pusher.data_push_service.ApiPusher'):
            self.service = DataPushService(api_url="http://localhost:8000/api", enabled=True)

    def test_convert_csv_row_valid_on_sale(self):
        row = {
            '数据源': '贝壳', '房源ID': 'BK001', '状态': '在售',
            '小区名': '阳光小区', '室': '3', '朝向': '南', '楼层': '5/18',
            '面积': '89.5', '挂牌价': '500', '上架时间': '2025-01-01',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNotNone(result)
        self.assertEqual(result['数据源'], '贝壳')
        self.assertEqual(result['房源ID'], 'BK001')
        self.assertEqual(result['状态'], '在售')
        self.assertEqual(result['室'], 3)
        self.assertAlmostEqual(result['面积'], 89.5)
        self.assertAlmostEqual(result['挂牌价'], 500.0)

    def test_convert_csv_row_valid_deal(self):
        row = {
            '数据源': '贝壳', '房源ID': 'BK002', '状态': '成交',
            '小区名': '阳光小区', '室': '2', '朝向': '北', '楼层': '3/6',
            '面积': '60.0', '成交价': '400', '成交时间': '2025-02-01',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNotNone(result)
        self.assertEqual(result['状态'], '成交')
        self.assertAlmostEqual(result['成交价'], 400.0)

    def test_convert_csv_row_missing_required_field(self):
        row = {
            '数据源': '贝壳', '房源ID': '', '状态': '在售',
            '小区名': '阳光小区', '室': '3', '朝向': '南', '楼层': '5/18',
            '面积': '89.5', '挂牌价': '500', '上架时间': '2025-01-01',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNone(result)

    def test_convert_csv_row_on_sale_missing_price(self):
        row = {
            '数据源': '贝壳', '房源ID': 'BK003', '状态': '在售',
            '小区名': '阳光小区', '室': '3', '朝向': '南', '楼层': '5/18',
            '面积': '89.5', '挂牌价': '', '上架时间': '2025-01-01',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNone(result)

    def test_convert_csv_row_deal_missing_deal_price(self):
        row = {
            '数据源': '贝壳', '房源ID': 'BK004', '状态': '成交',
            '小区名': '阳光小区', '室': '2', '朝向': '北', '楼层': '3/6',
            '面积': '60.0', '成交价': '', '成交时间': '2025-02-01',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNone(result)

    def test_convert_csv_row_unknown_status(self):
        row = {
            '数据源': '贝壳', '房源ID': 'BK005', '状态': '未知',
            '小区名': '阳光小区', '室': '3', '朝向': '南', '楼层': '5/18',
            '面积': '89.5',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNone(result)

    def test_convert_csv_row_with_optional_fields(self):
        row = {
            '数据源': '贝壳', '房源ID': 'BK006', '状态': '在售',
            '小区名': '阳光小区', '室': '3', '朝向': '南', '楼层': '5/18',
            '面积': '89.5', '挂牌价': '500', '上架时间': '2025-01-01',
            '厅': '2', '卫': '1', '物业类型': '住宅', '行政区': '朝阳',
            '商圈': '望京', '电梯': '有',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNotNone(result)
        self.assertEqual(result['厅'], 2)
        self.assertEqual(result['卫'], 1)
        self.assertEqual(result['物业类型'], '住宅')
        self.assertEqual(result['行政区'], '朝阳')
        self.assertTrue(result['电梯'])

    def test_convert_csv_row_deal_with_list_time(self):
        row = {
            '数据源': '贝壳', '房源ID': 'BK007', '状态': '成交',
            '小区名': '阳光小区', '室': '2', '朝向': '北', '楼层': '3/6',
            '面积': '60.0', '成交价': '400', '成交时间': '2025-02-01',
            '上架时间': '2024-12-01',
        }
        result = self.service._convert_csv_row_to_api_format(row)
        self.assertIsNotNone(result)
        self.assertIn('上架时间', result)


class TestDataPushServiceReadAndConvertCsv(unittest.TestCase):

    def setUp(self):
        with patch('pusher.data_push_service.ApiPusher'):
            self.service = DataPushService(api_url="http://localhost:8000/api", enabled=True)

    def test_read_and_convert_csv_nonexistent_file(self):
        result = self.service._read_and_convert_csv("nonexistent_file.csv")
        self.assertEqual(result, [])

    def test_read_and_convert_csv_valid_file(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig', newline='') as f:
            f.write('数据源,房源ID,状态,小区名,室,朝向,楼层,面积,挂牌价,上架时间\n')
            f.write('贝壳,BK001,在售,阳光小区,3,南,5/18,89.5,500,2025-01-01\n')
            csv_path = f.name

        try:
            result = self.service._read_and_convert_csv(csv_path)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]['房源ID'], 'BK001')
        finally:
            os.unlink(csv_path)

    def test_read_and_convert_csv_empty_file(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig', newline='') as f:
            f.write('数据源,房源ID,状态,小区名,室,朝向,楼层,面积,挂牌价,上架时间\n')
            csv_path = f.name

        try:
            result = self.service._read_and_convert_csv(csv_path)
            self.assertEqual(result, [])
        finally:
            os.unlink(csv_path)


class TestDataPushServicePushFromCsv(unittest.TestCase):

    @patch('pusher.data_push_service.ApiPusher')
    def test_push_from_csv_valid_file(self, MockApiPusher):
        mock_pusher_instance = MagicMock()
        mock_pusher_instance.push_batch.return_value = PushResult(1, 1, 0, [])
        MockApiPusher.return_value = mock_pusher_instance

        service = DataPushService(api_url="http://localhost:8000/api", enabled=True)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig', newline='') as f:
            f.write('数据源,房源ID,状态,小区名,室,朝向,楼层,面积,挂牌价,上架时间\n')
            f.write('贝壳,BK001,在售,阳光小区,3,南,5/18,89.5,500,2025-01-01\n')
            csv_path = f.name

        try:
            result = service.push_from_csv(csv_path)
            self.assertIsNotNone(result)
            self.assertEqual(result.total, 1)
        finally:
            os.unlink(csv_path)

    @patch('pusher.data_push_service.ApiPusher')
    def test_push_from_csv_empty_file(self, MockApiPusher):
        service = DataPushService(api_url="http://localhost:8000/api", enabled=True)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig', newline='') as f:
            f.write('数据源,房源ID,状态,小区名,室,朝向,楼层,面积,挂牌价,上架时间\n')
            csv_path = f.name

        try:
            result = service.push_from_csv(csv_path)
            self.assertIsNone(result)
        finally:
            os.unlink(csv_path)

    @patch('pusher.data_push_service.ApiPusher')
    def test_push_from_csv_nonexistent_file(self, MockApiPusher):
        service = DataPushService(api_url="http://localhost:8000/api", enabled=True)
        result = service.push_from_csv("nonexistent.csv")
        self.assertIsNone(result)


class TestDataPushServiceParseElevatorBoolean(unittest.TestCase):

    def setUp(self):
        with patch('pusher.data_push_service.ApiPusher'):
            self.service = DataPushService(api_url="http://localhost:8000/api", enabled=True)

    def test_parse_elevator_bool_true(self):
        self.assertTrue(self.service._parse_elevator_boolean(True))

    def test_parse_elevator_bool_false(self):
        self.assertFalse(self.service._parse_elevator_boolean(False))

    def test_parse_elevator_int_nonzero(self):
        self.assertTrue(self.service._parse_elevator_boolean(1))

    def test_parse_elevator_int_zero(self):
        self.assertFalse(self.service._parse_elevator_boolean(0))

    def test_parse_elevator_string_yes(self):
        self.assertTrue(self.service._parse_elevator_boolean("有"))

    def test_parse_elevator_string_no(self):
        self.assertFalse(self.service._parse_elevator_boolean("无"))

    def test_parse_elevator_string_true(self):
        self.assertTrue(self.service._parse_elevator_boolean("true"))

    def test_parse_elevator_string_1(self):
        self.assertTrue(self.service._parse_elevator_boolean("1"))


class TestDataPushServiceInvalidRecordFiltering(unittest.TestCase):
    """验证数值字段不合法的记录在推送前被剔除，避免整批被 422 拒绝"""

    @patch('pusher.data_push_service.ApiPusher')
    def test_invalid_records_filtered_before_push(self, MockApiPusher):
        mock_pusher_instance = MagicMock()
        mock_pusher_instance.push_batch.return_value = PushResult(1, 1, 0, [])
        MockApiPusher.return_value = mock_pusher_instance

        service = DataPushService(api_url="http://localhost:8000/api", enabled=True)
        records = [
            {"房源ID": "masked", "状态": "成交", "面积": 0.0, "成交价": 0.0},
            {"房源ID": "valid", "状态": "成交", "面积": 60.0, "成交价": 400.0},
        ]
        result = service.push_records(records)

        self.assertIsNotNone(result)
        mock_pusher_instance.push_batch.assert_called_once()
        pushed = mock_pusher_instance.push_batch.call_args[0][0]
        self.assertEqual([r["房源ID"] for r in pushed], ["valid"])
        self.assertEqual(result.total, 1)

    @patch('pusher.data_push_service.ApiPusher')
    def test_all_invalid_records_skips_request(self, MockApiPusher):
        mock_pusher_instance = MagicMock()
        MockApiPusher.return_value = mock_pusher_instance

        service = DataPushService(api_url="http://localhost:8000/api", enabled=True)
        result = service.push_records([
            {"房源ID": "masked", "状态": "成交", "面积": 0.0, "成交价": "3**"},
        ])

        self.assertIsNotNone(result)
        self.assertEqual(result.total, 0)
        mock_pusher_instance.push_batch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
