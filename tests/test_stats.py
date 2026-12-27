import unittest

from src.telemetry.stats import SessionStats


class SessionStatsTests(unittest.TestCase):
    def test_summary_lists_unique_problematic_card_texts(self):
        stats = SessionStats()
        stats.record_unknown_card_texts(["未知文字", "未知文字", "另一個未知文字"])

        summary = "\n".join(stats.render_summary_lines())

        self.assertIn("未識別卡片文字", summary)
        self.assertIn("- 未知文字", summary)
        self.assertIn("- 另一個未知文字", summary)
        self.assertEqual(summary.count("- 未知文字"), 1)


if __name__ == "__main__":
    unittest.main()
