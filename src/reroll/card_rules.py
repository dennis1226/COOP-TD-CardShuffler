from src.vision.ocr_engine import normalize_card_text


class CardRules:
    def __init__(
        self,
        target_keywords: list[str],
        effect_keywords: list[str] | None = None,
        reward_keywords: list[str] | None = None,
    ):
        self.target_keywords = list(target_keywords)
        self.effect_keywords = list(effect_keywords or [])
        self.reward_keywords = list(reward_keywords or [])

    def has_target_keyword(self, text: str) -> bool:
        if not text:
            return False
        return any(kw in text for kw in self.target_keywords)

    def evaluate_board(self, card_texts: dict) -> dict:
        """
        評估三張卡面的 OCR 文字狀態：
        回傳 decision: 'DRAW' | 'RESET_GOLD' | 'RESET_INVALID' | 'RESET_NO_TARGET'
        """
        rows = []
        has_gold_card = False
        has_invalid_card = False
        unknown_texts = []

        for name in ["左卡", "中卡", "右卡"]:
            display_txt = normalize_card_text(card_texts.get(name, ""))
            is_effect_text = any(kw in display_txt for kw in self.effect_keywords)
            is_reward_text = any(kw in display_txt for kw in self.reward_keywords)
            is_gold = is_reward_text and not is_effect_text
            is_green = is_effect_text

            if is_gold:
                has_gold_card = True
                tag = "⚠️ 金黃色獎勵卡"
            elif not is_green:
                has_invalid_card = True
                tag = "⚠️ 非綠色特效卡"
                unknown_texts.append(display_txt)
            else:
                tag = "✅ 綠底特效卡  "

            rows.append({
                "name": name,
                "tag": tag,
                "display_txt": display_txt,
            })

        combined_text = " ".join(card_texts.values())
        has_target = self.has_target_keyword(combined_text)
        verdict = {"rows": rows, "unknown_texts": unknown_texts}

        if has_gold_card:
            if has_target:
                reason_msg = "偵測到「兌換 10%」, 但也偵測到金黃色獎勵卡, 立即強制重開遊戲"
            else:
                reason_msg = "偵測到金黃色獎勵卡 -> 觸發安全機制，立即強制重開遊戲！"
            return {
                "decision": "RESET_GOLD",
                **verdict,
                "reason_msg": reason_msg,
            }

        if has_invalid_card:
            return {
                "decision": "RESET_INVALID",
                **verdict,
                "reason_msg": "偵測到非綠色特效卡 -> 觸發安全機制，立即強制重開遊戲！",
            }

        if has_target:
            return {
                "decision": "DRAW",
                **verdict,
                "reason_msg": "",
            }

        return {
            "decision": "RESET_NO_TARGET",
            **verdict,
            "reason_msg": "3張全綠底但無『兌換 10%』 -> 立即跳出強制重開刷下一輪！",
        }
