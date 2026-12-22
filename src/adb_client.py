import os
import random
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from src.telemetry.logger import clean_cmd_text


DEVICE_DISCOVERY_TIMEOUT_SEC = 3.0
DEVICE_DISCOVERY_POLL_SEC = 0.25


class AdbClient:
    def __init__(self, game_package: str, game_activity: str, logger):
        self.game_package = game_package
        self.game_activity = game_activity
        self.logger = logger
        self.adb_exe_path = None
        self.target_serial = None
        self.screen_w = 1080
        self.screen_h = 1920

    @staticmethod
    def find_adb_executable() -> str | None:
        possible_paths = [
            r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
            r"C:\Program Files (x86)\BlueStacks_nxt\HD-Adb.exe",
            r"D:\Program Files\BlueStacks_nxt\HD-Adb.exe",
            r"C:\Program Files\BlueStacks\HD-Adb.exe",
            "adb",
        ]
        for path in possible_paths:
            if path == "adb" or os.path.exists(path):
                try:
                    res = subprocess.run([path, "version"], capture_output=True, text=True, timeout=5)
                    if res.returncode == 0:
                        return path
                except Exception:
                    continue
        return None

    @staticmethod
    def get_bluestacks_port_map() -> dict[str, str]:
        port_map = {}
        conf_paths = [
            r"C:\ProgramData\BlueStacks_nxt\bluestacks.conf",
            r"D:\ProgramData\BlueStacks_nxt\bluestacks.conf",
            r"C:\ProgramData\BlueStacks\bluestacks.conf",
        ]
        for path in conf_paths:
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                    ports = dict(re.findall(r'bst\.instance\.([^.]+)\.status\.adb_port="(\d+)"', content))
                    names = dict(re.findall(r'bst\.instance\.([^.]+)\.display_name="([^"]+)"', content))
                    for inst, port in ports.items():
                        disp_name = names.get(inst, inst)
                        try:
                            if "\\u" in disp_name:
                                disp_name = disp_name.encode("utf-8").decode("unicode_escape")
                        except Exception:
                            pass
                        disp_name = clean_cmd_text(disp_name) or inst
                        port_map[f"127.0.0.1:{port}"] = disp_name
                except Exception:
                    pass
        return port_map

    def _get_connected_devices(self) -> list[str]:
        res = subprocess.run(
            [self.adb_exe_path, "devices"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return [line.strip() for line in res.stdout.splitlines()[1:] if "\tdevice" in line]

    def _wait_for_devices(self, expected_ports: set[str]) -> list[str]:
        deadline = time.monotonic() + DEVICE_DISCOVERY_TIMEOUT_SEC
        while True:
            lines = self._get_connected_devices()
            connected_ports = {line.split("\t")[0] for line in lines}
            if expected_ports.issubset(connected_ports):
                return lines
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return lines
            time.sleep(min(DEVICE_DISCOVERY_POLL_SEC, remaining))

    def _connect_port(self, target: str):
        try:
            subprocess.run(
                [self.adb_exe_path, "connect", target],
                capture_output=True,
                timeout=3,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    def run_cmd(self, args: list[str], binary: bool = False, timeout: int = 15):
        cmd = [self.adb_exe_path, "-s", self.target_serial] + args
        try:
            if binary:
                res = subprocess.run(cmd, capture_output=True, timeout=timeout)
                return res.stdout
            res = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout
            )
            out = (res.stdout + res.stderr).strip()
            if "error: closed" in out or "device offline" in out:
                subprocess.run([self.adb_exe_path, "connect", self.target_serial], capture_output=True, timeout=5)
                time.sleep(0.5)
                res = subprocess.run(
                    cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout
                )
                return res.stdout.strip()
            return res.stdout.strip()
        except subprocess.TimeoutExpired:
            return b"" if binary else ""
        except Exception:
            return b"" if binary else ""

    def connect_and_select_device(self) -> bool:
        self.adb_exe_path = self.find_adb_executable()
        if not self.adb_exe_path:
            self.logger.info("[錯誤] 找不到 BlueStacks 內建的 HD-Adb.exe！")
            return False

        try:
            subprocess.run([self.adb_exe_path, "start-server"], capture_output=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            pass

        port_name_map = self.get_bluestacks_port_map()

        try:
            lines = self._get_connected_devices()
        except (OSError, subprocess.SubprocessError) as exc:
            self.logger.info(f"[錯誤] 無法取得模擬器清單: {exc}")
            return False

        if not lines:
            ports_to_try = list(port_name_map.keys()) if port_name_map else [
                f"127.0.0.1:{p}" for p in range(5555, 5625, 10)
            ]
            with ThreadPoolExecutor(max_workers=min(8, len(ports_to_try))) as executor:
                list(executor.map(self._connect_port, ports_to_try))
            try:
                lines = (
                    self._wait_for_devices(set(port_name_map))
                    if port_name_map
                    else self._get_connected_devices()
                )
            except (OSError, subprocess.SubprocessError) as exc:
                self.logger.info(f"[錯誤] 無法取得模擬器清單: {exc}")
                return False

        elif port_name_map:
            connected_ports = {line.split("\t")[0] for line in lines}
            missing_ports = [target for target in port_name_map if target not in connected_ports]
            if missing_ports:
                self.logger.info(
                    f"[系統] 正在等待其餘 {len(missing_ports)} 台模擬器 ADB 就緒..."
                )
                with ThreadPoolExecutor(max_workers=min(8, len(missing_ports))) as executor:
                    list(executor.map(self._connect_port, missing_ports))
                try:
                    lines = self._wait_for_devices(set(port_name_map))
                except (OSError, subprocess.SubprocessError) as exc:
                    self.logger.info(f"[錯誤] 無法取得模擬器清單: {exc}")
                    return False

        if not lines:
            self.logger.info("\n[錯誤] 偵測不到任何已連線的 BlueStacks 模擬器！請確認已開啟 ADB 並儲存變更。")
            return False

        raw_devices = [line.split("\t")[0] for line in lines]
        bluestacks_devices = [d for d in raw_devices if d.startswith("127.0.0.1:")]
        if port_name_map:
            devices = [target for target in port_name_map if target in bluestacks_devices]
            devices.extend(target for target in bluestacks_devices if target not in port_name_map)
        else:
            devices = bluestacks_devices or raw_devices

        device_lines = []
        for idx, dev in enumerate(devices, start=1):
            inst_name = clean_cmd_text(port_name_map.get(dev, "BlueStacks 實例")) or "BlueStacks 實例"
            try:
                pkg_info = subprocess.run(
                    [self.adb_exe_path, "-s", dev, "shell", "dumpsys window"],
                    capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=5
                ).stdout
                status = "同盟塔防戰 執行中" if self.game_package in pkg_info else "模擬器桌面/其他"
            except Exception:
                status = "已連線"
            device_lines.append(f"  [{idx}] {inst_name} ({dev})  -> 狀態: {status}")
        self.logger.section(
            "  偵測到以下 BlueStacks 模擬器實例 (全背景 ADB 模式)：",
            device_lines,
            top_separator=False,
        )

        if len(devices) == 1:
            self.target_serial = devices[0]
            self.logger.info(f"[系統] 自動鎖定唯一模擬器：{self.target_serial}")
        else:
            while True:
                choice = input(f"請輸入要控制的模擬器編號 (1 ~ {len(devices)}) 後按 Enter：").strip()
                if choice.isdigit() and 1 <= int(choice) <= len(devices):
                    self.target_serial = devices[int(choice) - 1]
                    break
                self.logger.info("輸入無效，請重新輸入數字編號！")

        size_out = self.run_cmd(["shell", "wm", "size"])
        m = re.search(r"(\d+)x(\d+)", size_out)
        if m:
            self.screen_w, self.screen_h = int(m.group(1)), int(m.group(2))
        self.logger.info(f"[系統] 已鎖定 {self.target_serial} (解析度 {self.screen_w}x{self.screen_h})")
        return True

    def human_tap(self, coord_tuple: tuple[float, float, float, float]):
        cx, cy, rx, ry = coord_tuple
        offset_x = max(-rx, min(rx, random.gauss(0, rx * 0.45)))
        offset_y = max(-ry, min(ry, random.gauss(0, ry * 0.45)))

        x = int(self.screen_w * (cx + offset_x))
        y = int(self.screen_h * (cy + offset_y))
        hold_ms = random.randint(45, 125)
        end_x = x + random.randint(-1, 1)
        end_y = y + random.randint(-1, 1)
        self.run_cmd(["shell", "input", "swipe", str(x), str(y), str(end_x), str(end_y), str(hold_ms)])

    def launch_game(self):
        self.run_cmd(["shell", "am", "start", "-n", self.game_activity])

    def force_stop_game(self):
        self.run_cmd(["shell", "am", "force-stop", self.game_package])

    def is_game_in_foreground(self) -> bool:
        win_info = self.run_cmd(["shell", "dumpsys", "window"], timeout=4)
        return self.game_package in win_info

    def screenshot_png(self):
        raw_png = self.run_cmd(["exec-out", "screencap", "-p"], binary=True, timeout=8)
        if not raw_png:
            return None
        img_array = np.frombuffer(raw_png, dtype=np.uint8)
        return cv2.imdecode(img_array, cv2.IMREAD_COLOR)

    def screenshot_raw_fast(self):
        """純記憶體無壓縮原始像素抓取，完全不寫入硬碟 PNG"""
        raw = self.run_cmd(["exec-out", "screencap"], binary=True, timeout=6)
        expected_bytes = self.screen_w * self.screen_h * 4
        if raw and len(raw) >= expected_bytes + 12:
            header_len = len(raw) - expected_bytes
            rgba = np.frombuffer(raw[header_len:], dtype=np.uint8).reshape((self.screen_h, self.screen_w, 4))
            return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)
        return self.screenshot_png()
