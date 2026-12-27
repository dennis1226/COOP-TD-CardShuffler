import time


def format_duration(seconds: float) -> str:
    total_sec = max(0, int(seconds))
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours} 小時 {minutes} 分 {secs} 秒"
    if minutes > 0:
        return f"{minutes} 分 {secs} 秒"
    return f"{secs} 秒"


class SessionStats:
    def __init__(self):
        self.start_time = time.time()
        self.total_rounds = 0
        self.gold_card_resets = 0
        self.invalid_card_resets = 0
        self.green_skip_resets = 0
        self.no_faceup_resets = 0
        self.modal_fail_resets = 0
        self.cooldown_draws = 0
        self.problematic_card_texts = set()
        self.exit_reason = "關閉視窗或正常結束"

    def record_unknown_card_texts(self, texts: list[str]):
        for text in texts:
            cleaned = str(text).strip()
            if cleaned:
                self.problematic_card_texts.add(cleaned)

    def render_summary_lines(self) -> list[str]:
        elapsed = format_duration(time.time() - self.start_time)
        lines = [
            f"     • 結束原因             : {self.exit_reason}",
            f"     • 總掛機耗時           : {elapsed}",
            f"     • 總執行輪數           : {self.total_rounds} 輪",
            f"     • 偵測到金卡重開次數   : {self.gold_card_resets} 次",
            f"     • 非綠色特效重開次數   : {self.invalid_card_resets} 次",
            f"     • 綠卡無目標重開次數   : {self.green_skip_resets} 次",
            f"     • 未抓到亮牌重開次數   : {self.no_faceup_resets} 次",
            f"     • 視窗未開重開次數     : {self.modal_fail_resets} 次",
            f"     • 實際抽卡進冷卻次數   : {self.cooldown_draws} 次",
        ]
        lines.append("     • 未識別卡片文字       :")
        if self.problematic_card_texts:
            lines.extend(
                f"       - {text}" for text in sorted(self.problematic_card_texts)
            )
        else:
            lines.append("       - 無")
        return lines
