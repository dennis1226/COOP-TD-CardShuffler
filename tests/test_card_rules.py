import unittest

from src.reroll.card_rules import CardRules


class CardRulesTests(unittest.TestCase):
    def setUp(self):
        self.rules = CardRules(
            target_keywords=["兌換"],
            effect_keywords=["所有魔物", "召喚費用", "兌換費用", "任務獎勵", "起始"],
            reward_keywords=["獲得", "獲骨"],
        )

    def test_effect_text_is_classified_without_color_stats(self):
        verdict = self.rules.evaluate_board(
            {
                "左卡": "所有魔物暴擊傷害增加20%",
                "中卡": "召喚費用減少2",
                "右卡": "任務獎勵增加10%",
            },
        )

        self.assertEqual(verdict["decision"], "RESET_NO_TARGET")
        self.assertTrue(all(row["tag"].startswith("✅") for row in verdict["rows"]))

    def test_reward_text_is_still_classified_as_gold(self):
        verdict = self.rules.evaluate_board(
            {
                "左卡": "獲得1個票券",
                "中卡": "所有魔物攻擊力增加5%",
                "右卡": "起始魔石增加15",
            },
        )

        self.assertEqual(verdict["decision"], "RESET_GOLD")
        self.assertEqual(verdict["rows"][0]["tag"], "⚠️ 金黃色獎勵卡")

    def test_unknown_text_is_returned_for_summary(self):
        verdict = self.rules.evaluate_board(
            {
                "左卡": "未知卡片文字",
                "中卡": "所有魔物攻擊力增加5%",
                "右卡": "起始魔石增加15",
            },
        )

        self.assertEqual(verdict["decision"], "RESET_INVALID")
        self.assertEqual(verdict["unknown_texts"], ["未知卡片文字"])

    def test_unknown_text_is_returned_when_gold_card_takes_priority(self):
        verdict = self.rules.evaluate_board(
            {
                "左卡": "獲得1個票券",
                "中卡": "未知卡片文字",
                "右卡": "所有魔物攻擊力增加5%",
            },
        )

        self.assertEqual(verdict["decision"], "RESET_GOLD")
        self.assertEqual(verdict["unknown_texts"], ["未知卡片文字"])


if __name__ == "__main__":
    unittest.main()
