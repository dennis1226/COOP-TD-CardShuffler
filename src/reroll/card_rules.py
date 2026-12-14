from src.vision.ocr_engine import normalize_card_text


class CardRules:
    def __init__(self, target_keywords: list[str], gold_ratio_max: float, green_ratio_min: float):
        self.target_keywords = list(target_keywords)
        self.gold_ratio_max = float(gold_ratio_max)
        self.green_ratio_min = float(green_ratio_min)

    def has_target_keyword(self, text: str) -> bool:
        if not text:
            return False
        return any(kw in text for kw in self.target_keywords)

    def evaluate_board(self, slot_stats: dict, card_texts: dict) -> dict:
        """
        評估三張卡面的顏色與文字狀態：
        回傳 decision: 'DRAW' | 'RESET_GOLD' | 'RESET_INVALID' | 'RESET_NO_TARGET'
        """
        rows = []
        has_gold_card = False
        has_invalid_card = False

        for name in ["左卡", "中卡", "右卡"]:
            green_ratio, gold_ratio = slot_stats[name]
            display_txt = normalize_card_text(card_texts.get(name, ""))
            is_gold = gold_ratio > self.gold_ratio_max
            is_green = green_ratio >= self.green_ratio_min

            if is_gold:
                has_gold_card = True
                tag = "⚠️ 金黃色獎勵卡"
            elif not is_green:
                has_invalid_card = True
                tag = "⚠️ 非綠色特效卡"
            else:
                tag = "✅ 綠底特效卡  "

            rows.append({
                "name": name,
                "tag": tag,
                "green_ratio": green_ratio,
                "gold_ratio": gold_ratio,
                "display_txt": display_txt,
            })

        combined_text = " ".join(card_texts.values())
        has_target = self.has_target_keyword(combined_text)

        if has_gold_card:
            if has_target:
                reason_msg = "偵測到「兌換 10%」, 但也偵測到金黃色獎勵卡, 立即強制重開遊戲"
            else:
                reason_msg = "偵測到金黃色獎勵卡 -> 觸發安全機制，立即強制重開遊戲！"
            return {"decision": "RESET_GOLD", "rows": rows, "reason_msg": reason_msg}

        if has_invalid_card:
            return {
                "decision": "RESET_INVALID",
                "rows": rows,
                "reason_msg": "偵測到非綠色特效卡 -> 觸發安全機制，立即強制重開遊戲！",
            }

        if has_target:
            return {
                "decision": "DRAW",
                "rows": rows,
                "reason_msg": "",
            }

        return {
            "decision": "RESET_NO_TARGET",
            "rows": rows,
            "reason_msg": "3張全綠底但無『兌換 10%』 -> 立即跳出強制重開刷下一輪！",
        }
