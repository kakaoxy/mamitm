import sys
import os
import unittest

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils import BoundedSet


class TestBoundedSet(unittest.TestCase):

    def test_add_and_contains(self):
        bs = BoundedSet(capacity=10)
        bs.add("item1")
        bs.add("item2")
        self.assertIn("item1", bs)
        self.assertIn("item2", bs)
        self.assertNotIn("item3", bs)

    def test_deduplication(self):
        bs = BoundedSet(capacity=10)
        bs.add("item1")
        bs.add("item1")
        self.assertEqual(len(bs), 1)

    def test_capacity_limit(self):
        bs = BoundedSet(capacity=3)
        bs.add("a")
        bs.add("b")
        bs.add("c")
        # 容量已满，添加新项应淘汰最旧的
        bs.add("d")
        self.assertNotIn("a", bs)  # 最旧的 a 被淘汰
        self.assertIn("b", bs)
        self.assertIn("c", bs)
        self.assertIn("d", bs)
        self.assertEqual(len(bs), 3)

    def test_len(self):
        bs = BoundedSet(capacity=100)
        self.assertEqual(len(bs), 0)
        bs.add("x")
        self.assertEqual(len(bs), 1)
        bs.add("y")
        self.assertEqual(len(bs), 2)
        bs.add("x")  # 重复不增加
        self.assertEqual(len(bs), 2)


if __name__ == "__main__":
    unittest.main()
