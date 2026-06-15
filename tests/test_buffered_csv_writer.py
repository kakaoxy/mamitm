import sys
import os
import unittest
import tempfile
import csv

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils import BufferedCsvWriter


class TestBufferedCsvWriter(unittest.TestCase):

    def test_write_and_flush(self):
        headers = ["col1", "col2", "col3"]
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            path = f.name

        try:
            writer = BufferedCsvWriter(path, headers, flush_interval=100)
            writer.write([["a", "b", "c"], ["d", "e", "f"]])
            writer.flush()
            writer.close()

            with open(path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)
            # 第一行是 header，后面是数据
            self.assertEqual(rows[0], headers)
            self.assertEqual(rows[1], ["a", "b", "c"])
            self.assertEqual(rows[2], ["d", "e", "f"])
        finally:
            os.unlink(path)

    def test_auto_flush(self):
        headers = ["col1", "col2"]
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            path = f.name

        try:
            writer = BufferedCsvWriter(path, headers, flush_interval=3)
            # 写入3行，应触发自动flush
            writer.write([["1", "a"], ["2", "b"], ["3", "c"]])
            # 缓冲区应该已被清空（自动flush后）
            self.assertEqual(len(writer._buffer), 0)

            writer.close()

            with open(path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)
            # header + 3行数据
            self.assertEqual(len(rows), 4)
        finally:
            os.unlink(path)

    def test_close_flushes_remaining(self):
        headers = ["col1", "col2"]
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            path = f.name

        try:
            writer = BufferedCsvWriter(path, headers, flush_interval=100)
            # 写入少于 flush_interval 的行
            writer.write([["x", "y"]])
            # 缓冲区应该还有数据
            self.assertEqual(len(writer._buffer), 1)
            # close 应该 flush 剩余数据
            writer.close()

            with open(path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)
            # header + 1行数据
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1], ["x", "y"])
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
