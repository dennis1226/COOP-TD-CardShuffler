import re
from src.telemetry.logger import clean_cmd_text
from src.vision.color_analyzer import crop_rel_region


def normalize_card_text(text: str) -> str:
    """針對卡片與開獎文字的顯示淨化（僅清理背景透字與筆畫誤認，不影響判定）"""
    s = clean_cmd_text(text)
    if not s:
        return "(無文字)"
    s = re.sub(r"^[0-9_=\-]+", "", s).strip()
    s = re.sub(r"(難度.*|特性變更|變更|挑戰|遊玩)$", "", s).strip()
    s = s.replace("時聞", "時間").replace("費甩", "費用")
    s = re.sub(r"Z(?=\d)", "2", s)
    s = re.sub(r"(?<=\d)[OoQq]", "0", s)
    s = s.replace("兌換費用減少0%", "兌換費用減少10%")
    return s or "(無文字)"


class OcrEngine:
    def __init__(self, logger):
        self.logger = logger
        self.reader = None

    def initialize(self):
        self.logger.info("[系統] 正在載入繁體中文文字辨識模型，請稍候...")
        import easyocr
        self.reader = easyocr.Reader(["ch_tra", "en"], gpu=False)
        self.logger.info("[系統] 模型載入完成！開始全背景執行...")

    def read_region_text(self, full_img, rel_region: tuple[float, float, float, float]) -> str:
        cropped = crop_rel_region(full_img, rel_region)
        results = self.reader.readtext(cropped, detail=0)
        return "".join(results).strip()

    def read_region_boxes(self, full_img, rel_region: tuple[float, float, float, float]):
        cropped = crop_rel_region(full_img, rel_region)
        return self.reader.readtext(cropped, detail=1)
