import cv2
import numpy as np


def crop_rel_region(full_img, rel_region: tuple[float, float, float, float]):
    h, w, _ = full_img.shape
    rx, ry, rw, rh = rel_region
    x1 = int(w * rx)
    y1 = int(h * ry)
    x2 = int(w * (rx + rw))
    y2 = int(h * (ry + rh))
    return full_img[y1:y2, x1:x2]


class ColorAnalyzer:
    def __init__(self, detection_cfg: dict, regions_cfg: dict):
        self.color_present_min = float(detection_cfg["color_present_min"])
        self.gold_ratio_max = float(detection_cfg["gold_ratio_max"])
        self.green_ratio_min = float(detection_cfg["green_ratio_min"])
        self.bright_ratio_min = float(detection_cfg["bright_ratio_min"])

        self.hsv_gold_lower = np.array(detection_cfg["hsv_gold_lower"], dtype=np.uint8)
        self.hsv_gold_upper = np.array(detection_cfg["hsv_gold_upper"], dtype=np.uint8)
        self.hsv_green_lower = np.array(detection_cfg["hsv_green_lower"], dtype=np.uint8)
        self.hsv_green_upper = np.array(detection_cfg["hsv_green_upper"], dtype=np.uint8)
        self.hsv_bright_lower = np.array(detection_cfg["hsv_bright_lower"], dtype=np.uint8)
        self.hsv_bright_upper = np.array(detection_cfg["hsv_bright_upper"], dtype=np.uint8)

        self.top_bright_area = tuple(regions_cfg["card_top_bright"])
        self.card_color_slots = {
            k: tuple(v) for k, v in regions_cfg["card_color_slots"].items()
        }

    def analyze_frame(self, full_img) -> dict:
        """局部裁切後再轉 HSV，避免整幀高解析度色彩空間轉換，加快連拍速度"""
        top_bgr = crop_rel_region(full_img, self.top_bright_area)
        top_hsv = cv2.cvtColor(top_bgr, cv2.COLOR_BGR2HSV)
        top_pixels = max(top_hsv.shape[0] * top_hsv.shape[1], 1)
        bright_mask = cv2.inRange(top_hsv, self.hsv_bright_lower, self.hsv_bright_upper)
        bright_ratio = cv2.countNonZero(bright_mask) / top_pixels

        slot_stats = {}
        for name, region in self.card_color_slots.items():
            slot_bgr = crop_rel_region(full_img, region)
            slot_hsv = cv2.cvtColor(slot_bgr, cv2.COLOR_BGR2HSV)
            total_pixels = max(slot_hsv.shape[0] * slot_hsv.shape[1], 1)

            gold_mask = cv2.inRange(slot_hsv, self.hsv_gold_lower, self.hsv_gold_upper)
            gold_ratio = cv2.countNonZero(gold_mask) / total_pixels

            green_mask = cv2.inRange(slot_hsv, self.hsv_green_lower, self.hsv_green_upper)
            green_ratio = cv2.countNonZero(green_mask) / total_pixels

            slot_stats[name] = (green_ratio, gold_ratio)

        min_card_color = min((g + y) for (g, y) in slot_stats.values())
        avg_card_color = sum((g + y) for (g, y) in slot_stats.values()) / 3.0
        is_present = (bright_ratio >= self.bright_ratio_min) and (min_card_color >= self.color_present_min)
        slot_revealed = all(
            (g >= self.green_ratio_min) or (y > self.gold_ratio_max)
            for (g, y) in slot_stats.values()
        )
        score = (bright_ratio * 2.0) + min_card_color + avg_card_color if is_present else -1.0

        return {
            "slot_stats": slot_stats,
            "bright_ratio": bright_ratio,
            "is_present": is_present,
            "slot_revealed": slot_revealed,
            "score": score,
        }
