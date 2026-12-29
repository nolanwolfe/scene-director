import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evals.cost import UsageTotals, mock_usage


class TestCost(unittest.TestCase):
    def test_mock_usage_is_zero_and_na(self):
        record = mock_usage()
        self.assertEqual(record["api_calls"], 0)
        self.assertEqual(record["input_tokens"], 0)
        self.assertIsNone(record["estimated_usd"])
        self.assertIn("not applicable", record["note"])

    def test_accumulates_dict_and_object_usage(self):
        totals = UsageTotals()
        totals.add({"input_tokens": 1000, "output_tokens": 500})

        class Usage:
            input_tokens = 2000
            output_tokens = 250
            cache_creation_input_tokens = 100
            cache_read_input_tokens = 900

        totals.add(Usage())
        self.assertEqual(totals.api_calls, 2)
        self.assertEqual(totals.input_tokens, 3000)
        self.assertEqual(totals.output_tokens, 750)
        # (3000+100) in @ $10/Mtok + 750 out @ $50/Mtok
        self.assertAlmostEqual(totals.estimate_usd(10, 50), 0.0685)

    def test_no_rates_no_estimate(self):
        totals = UsageTotals()
        totals.add({"input_tokens": 10, "output_tokens": 10})
        self.assertIsNone(totals.estimate_usd())


if __name__ == "__main__":
    unittest.main()
