import os
import re
from datetime import datetime


SECTION_SEPARATOR = "=" * 70


def clean_cmd_text(text: str) -> str:
    """淨化終端機與日誌字串：移除替換字元與異常符號，避免 CMD 亂碼"""
    if not text:
        return ""
    s = str(text).replace("\ufffd", "")
    s = re.sub(r"[^\u4e00-\u9fff\u3400-\u4dbfA-Za-z0-9%％+\-：:，。！？、()（）/ ]", "", s)
    return re.sub(r"\s+", " ", s).strip()


class AppLogger:
    def __init__(self, log_dir: str = None, enable_file_log: bool = True):
        self.enable_file_log = enable_file_log
        self.log_file_path = None
        if enable_file_log and log_dir:
            os.makedirs(log_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.log_file_path = os.path.join(log_dir, f"reroll_{stamp}.log")

    def info(self, msg: str = "", write_file: bool = True):
        print(msg, flush=True)
        if write_file and self.enable_file_log and self.log_file_path:
            try:
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                line = f"[{ts}] {msg}" if msg.strip() else ""
                with open(self.log_file_path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except Exception:
                pass

    def section(
        self,
        title: str,
        lines: list[str] | None = None,
        top_separator: bool = True,
    ):
        if top_separator:
            self.info(SECTION_SEPARATOR)
        self.info(title)
        for line in lines or []:
            self.info(line)
        self.info(SECTION_SEPARATOR)
