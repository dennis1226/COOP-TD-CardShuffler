import warnings
warnings.filterwarnings("ignore", category=UserWarning)

import os
import sys
import time

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.adb_client import AdbClient
from src.config_loader import load_settings, resolve_project_root
from src.reroll.card_rules import CardRules
from src.reroll.state_machine import RerollStateMachine
from src.telemetry.logger import AppLogger
from src.telemetry.stats import SessionStats
from src.vision.color_analyzer import ColorAnalyzer
from src.vision.ocr_engine import OcrEngine


def cleanup_temp_files(root_dir: str):
    for fname in ["last_debug_capture.png"]:
        target = os.path.join(root_dir, fname)
        if os.path.exists(target):
            try:
                os.remove(target)
            except Exception:
                pass


def log_phase_duration(logger, label: str, started_at: float):
    elapsed = time.perf_counter() - started_at
    logger.info(f"[計時] {label}：{elapsed:.2f} 秒")


def main():
    root_dir = resolve_project_root()
    cleanup_temp_files(root_dir)

    settings, cfg_path = load_settings()
    logger = AppLogger(log_dir=os.path.join(root_dir, "logs"), enable_file_log=True)
    stats = SessionStats()

    header_lines = [f"  設定檔：{cfg_path}"]
    if logger.log_file_path:
        header_lines.append(f"  日誌檔：{logger.log_file_path}")
    logger.section("  同盟塔防戰 - 全背景 ADB 自動洗幸運卡工具", header_lines)

    try:
        adb = AdbClient(
            game_package=settings["game"]["package"],
            game_activity=settings["game"]["activity"],
            logger=logger,
        )
        adb_started_at = time.perf_counter()
        if not adb.connect_and_select_device():
            log_phase_duration(logger, "ADB 裝置連線", adb_started_at)
            stats.exit_reason = "未偵測到可用模擬器或連線中止"
            return
        log_phase_duration(logger, "ADB 裝置連線", adb_started_at)

        initial_launch_at = time.perf_counter()
        adb.launch_game()
        log_phase_duration(logger, "遊戲啟動指令", initial_launch_at)

        ocr = OcrEngine(logger=logger)
        ocr_started_at = time.perf_counter()
        ocr.initialize()
        log_phase_duration(logger, "OCR 模型載入", ocr_started_at)

        color_analyzer = ColorAnalyzer(
            detection_cfg=settings["detection"],
            regions_cfg=settings["regions"],
        )
        rules = CardRules(
            target_keywords=settings["game"]["target_keywords"],
            gold_ratio_max=settings["detection"]["gold_ratio_max"],
            green_ratio_min=settings["detection"]["green_ratio_min"],
        )
        machine = RerollStateMachine(
            settings=settings,
            adb=adb,
            color_analyzer=color_analyzer,
            ocr=ocr,
            rules=rules,
            stats=stats,
            logger=logger,
        )

        exit_reason = machine.run_forever(initial_launch_at=initial_launch_at)
        stats.exit_reason = exit_reason
    except KeyboardInterrupt:
        stats.exit_reason = "手動中斷執行"
    finally:
        cleanup_temp_files(root_dir)
        logger.info("")
        logger.section("  📊 本次掛機統計摘要：", stats.render_summary_lines())


if __name__ == "__main__":
    main()
