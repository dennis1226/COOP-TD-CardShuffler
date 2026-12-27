import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.reroll.state_machine import RerollStateMachine


class FakeLogger:
    def info(self, *args, **kwargs):
        pass


class BurstCaptureTests(unittest.TestCase):
    def test_gold_decision_records_unknown_text(self):
        settings = {
            "rel_coords": {},
            "regions": {
                "card_text_slots": {
                    "左卡": [0.0, 0.0, 1.0, 1.0],
                    "中卡": [0.0, 0.0, 1.0, 1.0],
                    "右卡": [0.0, 0.0, 1.0, 1.0],
                }
            },
            "timing": {
                "burst_max_duration_sec": 1.0,
                "burst_min_before_stop_sec": 0.0,
                "burst_stable_hits_required": 1,
                "hit_target_total_wait_sec": 7.0,
            },
        }
        adb = SimpleNamespace(screenshot_raw_fast=Mock(return_value=object()))
        color = SimpleNamespace(
            analyze_frame=Mock(
                return_value={
                    "is_present": True,
                    "score": 1.0,
                    "slot_revealed": True,
                }
            )
        )
        ocr = SimpleNamespace(read_region_text=Mock(return_value=""))
        rules = SimpleNamespace(
            evaluate_board=Mock(
                return_value={
                    "decision": "RESET_GOLD",
                    "rows": [],
                    "unknown_texts": ["未知卡片文字"],
                    "reason_msg": "偵測到金黃色獎勵卡",
                }
            )
        )
        stats = SimpleNamespace(
            gold_card_resets=0,
            record_unknown_card_texts=Mock(),
        )
        machine = RerollStateMachine(
            settings=settings,
            adb=adb,
            color_analyzer=color,
            ocr=ocr,
            rules=rules,
            stats=stats,
            logger=FakeLogger(),
        )

        self.assertFalse(machine._burst_capture_and_evaluate())

        stats.record_unknown_card_texts.assert_called_once_with(["未知卡片文字"])
        self.assertEqual(stats.gold_card_resets, 1)


if __name__ == "__main__":
    unittest.main()
