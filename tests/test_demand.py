import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demand


class TestDemand(unittest.TestCase):
    def test_saturated_topic(self):
        results = [{"title": "The Isdal Woman Unsolved Mystery", "views": 900000}
                   for _ in range(6)]
        d = demand.score_demand("Isdal Woman case",
                                "The Isdal Woman Nobody Can Explain", results)
        self.assertTrue(d["saturated"])
        self.assertLess(d["score"], 40)

    def test_fresh_topic(self):
        results = [{"title": "Local news report about a bank", "views": 20000},
                   {"title": "How vaults work", "views": 30000}]
        d = demand.score_demand("1928 trust heist vault",
                                "The Million-Dollar Trust Heist", results)
        self.assertFalse(d["saturated"])
        self.assertGreaterEqual(d["score"], 60)

    def test_no_results_neutral(self):
        d = demand.score_demand("x", "y", [])
        self.assertFalse(d["saturated"])


if __name__ == "__main__":
    unittest.main()
