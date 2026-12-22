import random
import time
from src.telemetry.logger import clean_cmd_text
from src.vision.ocr_engine import normalize_card_text


def sleep_check(seconds: float):
    remaining = max(0.0, float(seconds))
    while remaining > 0:
        step = min(0.1, remaining)
        time.sleep(step)
        remaining -= step


def human_sleep(base_sec: float, min_offset: float = 0.0, max_offset: float = 1.2):
    actual = max(0.3, float(base_sec) + random.uniform(float(min_offset), float(max_offset)))
    sleep_check(actual)


class RerollStateMachine:
    def __init__(self, settings: dict, adb, color_analyzer, ocr, rules, stats, logger):
        self.cfg = settings
        self.adb = adb
        self.color = color_analyzer
        self.ocr = ocr
        self.rules = rules
        self.stats = stats
        self.logger = logger

        self.coords = {k: tuple(v) for k, v in settings["rel_coords"].items()}
        self.regions = settings["regions"]
        self.timing = settings["timing"]
        self.cached_draw_btn_coord = None

    def _find_and_click_lucky_card_btn(self) -> bool:
        full_img = self.adb.screenshot_png()
        if full_img is not None:
            h, w, _ = full_img.shape
            sidebar_region = tuple(self.regions["right_sidebar"])
            rx, ry, _, _ = sidebar_region
            results = self.ocr.read_region_boxes(full_img, sidebar_region)
            for bbox, text, _ in results:
                if "幸運" in text or "幸运" in text or "卡片" in text:
                    xs = [pt[0] for pt in bbox]
                    ys = [pt[1] for pt in bbox]
                    text_center_x = sum(xs) / 4.0
                    text_center_y = sum(ys) / 4.0

                    raw_rel_x = rx + (text_center_x / w)
                    rel_x = max(0.895, min(0.930, raw_rel_x))
                    rel_y = max(0.20, min(0.45, ry + (text_center_y / h) - 0.028))

                    safe_label = clean_cmd_text(text) or "抽取幸運卡片"
                    self.logger.info(f"  [定位] 點擊右側『{safe_label}』 ({rel_x:.3f}, {rel_y:.3f})")
                    self.adb.human_tap((rel_x, rel_y, 0.010, 0.010))
                    return True

        self.logger.info("  [定位] 點擊右側『抽取幸運卡片』 (0.915, 0.305)")
        self.adb.human_tap(self.coords["lucky_card_fallback"])
        return False

    def _locate_draw_btn_via_ocr(self, full_img):
        if full_img is None:
            return None
        h, w, _ = full_img.shape
        area = tuple(self.regions["draw_btn_check"])
        ax, ay, _, _ = area
        results = self.ocr.read_region_boxes(full_img, area)
        for bbox, text, _ in results:
            if "抽取" in text or "卡片" in text:
                xs = [pt[0] for pt in bbox]
                ys = [pt[1] for pt in bbox]
                cx = ax + ((sum(xs) / 4.0) / w)
                cy = ay + ((sum(ys) / 4.0) / h)
                return (cx, cy, 0.025, 0.012)
        return None

    def _click_modal_draw_btn(self, full_img=None, force_ocr: bool = False):
        if not force_ocr and self.cached_draw_btn_coord is not None:
            cx, cy, rx, ry = self.cached_draw_btn_coord
            self.logger.info(f"  [定位] 使用快取座標點擊『抽取卡片』 ({cx:.3f}, {cy:.3f})")
            self.adb.human_tap((cx, cy, rx, ry))
            return

        if full_img is None:
            full_img = self.adb.screenshot_raw_fast()
        found = self._locate_draw_btn_via_ocr(full_img)
        if found is not None:
            self.cached_draw_btn_coord = found
            cx, cy, _, _ = found
            self.logger.info(f"  [定位] 辨識並點擊『抽取卡片』 ({cx:.3f}, {cy:.3f})")
            self.adb.human_tap(found)
            return

        cx, cy, _, _ = self.coords["draw_btn"]
        self.logger.info(f"  [定位] 點擊『抽取卡片』 ({cx:.3f}, {cy:.3f})")
        self.adb.human_tap(self.coords["draw_btn"])

    def _check_modal_and_claimed_state(self):
        full_img = self.adb.screenshot_raw_fast()
        if full_img is None:
            return False, False, None

        btn_text = self.ocr.read_region_text(full_img, tuple(self.regions["draw_btn_check"]))
        notice_text = self.ocr.read_region_text(full_img, tuple(self.regions["already_claimed"]))

        combined = btn_text + notice_text
        is_opened = any(k in combined for k in ["抽取", "卡片", "明天", "獎勵", "奖励", "套用"])
        if not is_opened:
            self.logger.info("  [防誤觸] 抽卡視窗尚未開啟，準備等待並重試...")
            return False, False, None

        claimed_keywords = ["明天", "獎勵卡片", "奖励卡片", "再次抽取", "抽中"]
        already_claimed = any(k in notice_text for k in claimed_keywords)
        return True, already_claimed, full_img

    def _burst_capture_and_evaluate(self) -> bool:
        max_duration = float(self.timing["burst_max_duration_sec"])
        min_before_stop = float(self.timing["burst_min_before_stop_sec"])
        stable_hits_req = int(self.timing["burst_stable_hits_required"])
        hit_total_wait = float(self.timing["hit_target_total_wait_sec"])

        self.logger.info(f"  [連拍] 啟動極速連拍 (亮牌即停，最長 {max_duration:.1f} 秒)...")

        best_img = None
        best_slot_stats = None
        best_score = -1.0
        captured_count = 0
        stable_reveal_hits = 0

        start_time = time.time()
        while (time.time() - start_time) < max_duration:
            img = self.adb.screenshot_raw_fast()
            if img is not None:
                captured_count += 1
                analysis = self.color.analyze_frame(img)
                if analysis["is_present"]:
                    if analysis["score"] > best_score:
                        best_score = analysis["score"]
                        best_img = img
                        best_slot_stats = analysis["slot_stats"]

                    if analysis["slot_revealed"]:
                        stable_reveal_hits += 1
                    else:
                        stable_reveal_hits = 0

                    if (time.time() - start_time) >= min_before_stop and stable_reveal_hits >= stable_hits_req:
                        break

        self.logger.info("  ------------------------------------------------------------------")
        self.logger.info(f"  📋 牌面分析報告 (共連拍 {captured_count} 幀)：")

        if best_img is None:
            self.stats.no_faceup_resets += 1
            self.logger.info("     ❌ 狀態：連拍期間未捕捉到 3 張卡片同時亮出正面")
            self.logger.info("  👉 判斷：異常或未抓到亮牌 -> 立即強制重開遊戲！")
            self.logger.info("  ------------------------------------------------------------------")
            return False

        card_texts = {}
        for name, region in self.regions["card_text_slots"].items():
            card_texts[name] = self.ocr.read_region_text(best_img, tuple(region))

        verdict = self.rules.evaluate_board(best_slot_stats, card_texts)
        for row in verdict["rows"]:
            self.logger.info(
                f"     • {row['name']} : [{row['tag']}] 綠={row['green_ratio']:5.1%} | 金={row['gold_ratio']:5.1%}  -> {row['display_txt']}"
            )

        decision = verdict["decision"]
        if decision == "RESET_GOLD":
            self.stats.gold_card_resets += 1
            self.logger.info(f"  👉 判斷：{verdict['reason_msg']}")
            self.logger.info("  ------------------------------------------------------------------")
            return False

        if decision == "RESET_INVALID":
            self.stats.invalid_card_resets += 1
            self.logger.info(f"  👉 判斷：{verdict['reason_msg']}")
            self.logger.info("  ------------------------------------------------------------------")
            return False

        if decision == "DRAW":
            elapsed = time.time() - start_time
            remain_wait = max(0.0, hit_total_wait - elapsed)
            self.logger.info(
                f"  👉 判斷：🎯 3張全綠底且內含『兌換 10%』 -> 等 {hit_total_wait:.1f} 秒後再抽取 (尚需等待 {remain_wait:.1f} 秒)！"
            )
            if remain_wait > 0:
                sleep_check(remain_wait)
            self.logger.info("  ------------------------------------------------------------------")
            return True

        self.stats.green_skip_resets += 1
        self.logger.info(f"  👉 判斷：{verdict['reason_msg']}")
        self.logger.info("  ------------------------------------------------------------------")
        return False

    def _verify_final_reward(self) -> bool:
        retries = int(self.timing["reveal_retry_count"])
        retry_wait = float(self.timing["reveal_retry_wait_sec"])
        wide_area = tuple(self.regions["card_reveal_wide"])

        for attempt in range(retries):
            full_img = self.adb.screenshot_png()
            if full_img is not None:
                full_text = self.ocr.read_region_text(full_img, wide_area)
                cleaned_display = normalize_card_text(full_text)
                self.logger.info(f"  [開獎] 最終抽中卡片內容：{cleaned_display}")

                if self.rules.has_target_keyword(full_text):
                    return True
                if full_text and cleaned_display != "(無文字)":
                    return False

            if attempt < retries - 1:
                self.logger.info(f"  [開獎] 畫面尚未定格或文字較模糊，等待 {retry_wait:.1f} 秒後再次確認...")
                sleep_check(retry_wait)

        full_img = self.adb.screenshot_png()
        if full_img is not None:
            mid_text = self.ocr.read_region_text(full_img, tuple(self.regions["card_text_slots"]["中卡"]))
            if self.rules.has_target_keyword(mid_text):
                self.logger.info("  [開獎] 保底確認命中【兌換費用減少10%】！")
                return True

        return False

    def _reset_app(self):
        self.logger.info("  [動作] 正在背景強制關閉遊戲並重新啟動...")
        self.adb.force_stop_game()
        human_sleep(
            self.timing["reset_app_wait_base_sec"],
            0.0,
            self.timing["reset_app_wait_offset_max_sec"],
        )

    def _enter_cooldown(self):
        self.stats.cooldown_draws += 1
        self.adb.human_tap(self.coords["close_x"])
        base_cd = int(self.timing["cooldown_base_sec"])
        off_min = float(self.timing["cooldown_offset_min_sec"])
        off_max = float(self.timing["cooldown_offset_max_sec"])
        cooldown_total = int(base_cd + random.uniform(off_min, off_max))
        self.logger.info(f"  [冷卻] 已關閉視窗，進入冷卻 {cooldown_total} 秒 ({base_cd}秒硬底線 + 隨機延遲)...")
        for remaining in range(cooldown_total, 0, -30):
            self.logger.info(f"         距離下次抽卡還有約 {remaining} 秒... (直接關閉 CMD 視窗即可結束)")
            sleep_check(min(30, remaining))

    def run_forever(self, initial_launch_at: float | None = None) -> str:
        min_initial_wait = float(self.timing["min_initial_wait_sec"])
        load_min = float(self.timing["max_load_wait_min_sec"])
        load_max = float(self.timing["max_load_wait_max_sec"])
        poll_interval = float(self.timing["poll_interval_sec"])

        modal_retries = int(self.timing["modal_retry_count"])
        modal_wait_base = float(self.timing["modal_wait_base_sec"])
        modal_wait_off = float(self.timing["modal_wait_offset_max_sec"])

        pre_mid_base = float(self.timing["pre_tap_middle_base_sec"])
        pre_mid_off = float(self.timing["pre_tap_middle_offset_max_sec"])
        post_mid_base = float(self.timing["post_tap_middle_base_sec"])
        post_mid_off = float(self.timing["post_tap_middle_offset_max_sec"])

        while True:
            self.stats.total_rounds += 1
            max_load_wait = random.uniform(load_min, load_max)
            self.logger.section(f"  🔄 [第 {self.stats.total_rounds} 輪] 啟動《同盟塔防戰》")
            if initial_launch_at is None:
                self.adb.launch_game()
                initial_wait = min_initial_wait
            else:
                elapsed = time.perf_counter() - initial_launch_at
                initial_wait = max(0.0, min_initial_wait - elapsed)
                initial_launch_at = None
                self.logger.info(
                    f"[計時] 首輪載入等待：剩餘 {initial_wait:.2f} 秒（遊戲已啟動 {elapsed:.2f} 秒）"
                )
            sleep_check(initial_wait)

            poll_start = time.time()
            while (time.time() - poll_start + min_initial_wait) < max_load_wait:
                if self.adb.is_game_in_foreground():
                    probe_img = self.adb.screenshot_png()
                    if probe_img is not None:
                        joined_hits = self.ocr.read_region_text(
                            probe_img, tuple(self.regions["right_sidebar"])
                        )
                        if any(k in joined_hits for k in ["幸運", "幸运", "卡片", "抽取", "套用"]):
                            elapsed_load = min_initial_wait + (time.time() - poll_start)
                            self.logger.info(
                                f"  [就緒] 偵測到遊戲介面已載入完成 (耗時 {elapsed_load:.1f} 秒)，提前切入！"
                            )
                            break
                sleep_check(poll_interval)

            while True:
                modal_opened = False
                already_claimed = False
                modal_img = None
                for retry in range(modal_retries):
                    self._find_and_click_lucky_card_btn()
                    human_sleep(modal_wait_base, 0.0, modal_wait_off)
                    opened, claimed, checked_img = self._check_modal_and_claimed_state()
                    if opened:
                        modal_opened = True
                        already_claimed = claimed
                        modal_img = checked_img
                        break
                    if retry < modal_retries - 1:
                        sleep_check(modal_wait_base)

                if not modal_opened:
                    self.stats.modal_fail_resets += 1
                    self.logger.info("  [異常] 多次嘗試仍無法開啟抽卡視窗，安全重開遊戲...")
                    self._reset_app()
                    break

                if already_claimed:
                    self.logger.info("\n  [結束] 偵測到今日已抽過獎勵卡（需等待至明日 8 點重置），程式自動結束！")
                    return "今日已抽過獎勵卡（達每日上限）"

                self._click_modal_draw_btn(full_img=modal_img, force_ocr=False)

                if not self._burst_capture_and_evaluate():
                    self._reset_app()
                    break

                self.logger.info("  [抽卡] 確認符合條件！等待洗牌停穩後抽取中間卡片...")
                human_sleep(pre_mid_base, 0.0, pre_mid_off)
                self.adb.human_tap(self.coords["middle_card"])
                human_sleep(post_mid_base, 0.0, post_mid_off)

                if self._verify_final_reward():
                    self.logger.info("\n  🎉🎉🎉 恭喜！已成功抽中【兌換費用減少10%】！程式自動結束。 🎉🎉🎉")
                    return "成功抽中【兌換費用減少10%】"
                else:
                    self.logger.info("  [結果] 可惜抽中另外兩張特效卡（未中兌換10%），準備進入冷卻...")
                    self._enter_cooldown()