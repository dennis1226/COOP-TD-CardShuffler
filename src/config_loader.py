import copy
import json
import os
import sys

DEFAULT_SETTINGS = {
    "game": {
        "package": "com.percent.aos.cooptd",
        "activity": "com.percent.aos.cooptd/com.unity3d.player.UnityPlayerActivity",
        "target_keywords": [
            "兌換",
            "兑换"
        ],
        "effect_keywords": [
            "任務獎勵",
            "兌換費用",
            "召喚費用",
            "所有",
            "敵人",
            "魔物",
            "金幣",
            "魔石",
            "通緝犯"
        ],
        "reward_keywords": [
            "鑽石",
            "銀幣",
            "票券",
            "魔神石"
        ]
    },
    "timing": {
        "min_initial_wait_sec": 18.0,
        "max_load_wait_min_sec": 32.0,
        "max_load_wait_max_sec": 36.0,
        "poll_interval_sec": 2.0,
        "modal_retry_count": 3,
        "modal_wait_base_sec": 1.8,
        "modal_wait_offset_max_sec": 0.6,
        "burst_max_duration_sec": 7.0,
        "burst_min_before_stop_sec": 1.2,
        "burst_stable_hits_required": 2,
        "hit_target_total_wait_sec": 7.0,
        "pre_tap_middle_base_sec": 0.9,
        "pre_tap_middle_offset_max_sec": 0.3,
        "post_tap_middle_base_sec": 2.4,
        "post_tap_middle_offset_max_sec": 0.5,
        "reveal_retry_count": 3,
        "reveal_retry_wait_sec": 1.5,
        "cooldown_base_sec": 300,
        "cooldown_offset_min_sec": 4,
        "cooldown_offset_max_sec": 18,
        "reset_app_wait_base_sec": 1.5,
        "reset_app_wait_offset_max_sec": 0.8
    },
    "detection": {
        "color_present_min": 0.2,
        "gold_ratio_max": 0.05,
        "green_ratio_min": 0.25,
        "bright_ratio_min": 0.1,
        "hsv_gold_lower": [
            14,
            110,
            170
        ],
        "hsv_gold_upper": [
            34,
            255,
            255
        ],
        "hsv_green_lower": [
            45,
            35,
            60
        ],
        "hsv_green_upper": [
            98,
            255,
            245
        ],
        "hsv_bright_lower": [
            15,
            5,
            200
        ],
        "hsv_bright_upper": [
            95,
            120,
            255
        ]
    },
    "rel_coords": {
        "lucky_card_fallback": [
            0.915,
            0.305,
            0.012,
            0.012
        ],
        "draw_btn": [
            0.5,
            0.84,
            0.045,
            0.015
        ],
        "middle_card": [
            0.5,
            0.53,
            0.04,
            0.055
        ],
        "close_x": [
            0.855,
            0.255,
            0.008,
            0.008
        ]
    },
    "regions": {
        "right_sidebar": [
            0.83,
            0.18,
            0.15,
            0.45
        ],
        "already_claimed": [
            0.15,
            0.65,
            0.7,
            0.14
        ],
        "draw_btn_check": [
            0.3,
            0.78,
            0.4,
            0.11
        ],
        "card_top_bright": [
            0.045,
            0.35,
            0.91,
            0.12
        ],
        "card_reveal_wide": [
            0.32,
            0.5,
            0.36,
            0.16
        ],
        "card_color_slots": {
            "左卡": [
                0.045,
                0.54,
                0.265,
                0.15
            ],
            "中卡": [
                0.367,
                0.54,
                0.265,
                0.15
            ],
            "右卡": [
                0.69,
                0.54,
                0.265,
                0.15
            ]
        },
        "card_text_slots": {
            "左卡": [
                0.042,
                0.545,
                0.27,
                0.11
            ],
            "中卡": [
                0.365,
                0.545,
                0.27,
                0.11
            ],
            "右卡": [
                0.688,
                0.545,
                0.27,
                0.11
            ]
        }
    }
}


def _deep_merge(base: dict, override: dict) -> dict:
    merged = copy.deepcopy(base)
    if not isinstance(override, dict):
        return merged
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def _validate_settings(cfg: dict) -> dict:
    t = cfg["timing"]
    t["min_initial_wait_sec"] = max(1.0, float(t["min_initial_wait_sec"]))
    t["max_load_wait_min_sec"] = max(t["min_initial_wait_sec"], float(t["max_load_wait_min_sec"]))
    t["max_load_wait_max_sec"] = max(t["max_load_wait_min_sec"], float(t["max_load_wait_max_sec"]))
    t["poll_interval_sec"] = max(0.5, float(t["poll_interval_sec"]))
    t["modal_retry_count"] = max(1, int(t["modal_retry_count"]))
    t["burst_max_duration_sec"] = max(2.0, float(t["burst_max_duration_sec"]))
    t["burst_min_before_stop_sec"] = max(
        0.3,
        min(float(t["burst_min_before_stop_sec"]), float(t["burst_max_duration_sec"]) - 0.2),
    )
    t["burst_stable_hits_required"] = max(1, int(t["burst_stable_hits_required"]))
    t["hit_target_total_wait_sec"] = max(0.0, float(t["hit_target_total_wait_sec"]))
    t["reveal_retry_count"] = max(1, int(t["reveal_retry_count"]))
    t["cooldown_base_sec"] = max(10, int(t["cooldown_base_sec"]))

    d = cfg["detection"]
    for key in ["color_present_min", "gold_ratio_max", "green_ratio_min", "bright_ratio_min"]:
        val = float(d[key])
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"detection.{key} 必須介於 0.0 與 1.0 之間，目前為 {val}")
        d[key] = val

    for hsv_key in [
        "hsv_gold_lower", "hsv_gold_upper",
        "hsv_green_lower", "hsv_green_upper",
        "hsv_bright_lower", "hsv_bright_upper"
    ]:
        arr = d[hsv_key]
        if not (isinstance(arr, list) and len(arr) == 3):
            raise ValueError(f"detection.{hsv_key} 必須為長度 3 的陣列")

    for name, coords in cfg["rel_coords"].items():
        if not (isinstance(coords, list) and len(coords) == 4):
            raise ValueError(f"rel_coords.{name} 必須為長度 4 的陣列")

    for reg_name in ["right_sidebar", "already_claimed", "draw_btn_check", "card_top_bright", "card_reveal_wide"]:
        reg = cfg["regions"][reg_name]
        if not (isinstance(reg, list) and len(reg) == 4):
            raise ValueError(f"regions.{reg_name} 必須為長度 4 的陣列")

    for slot_group in ["card_color_slots", "card_text_slots"]:
        for slot_name, reg in cfg["regions"][slot_group].items():
            if not (isinstance(reg, list) and len(reg) == 4):
                raise ValueError(f"regions.{slot_group}.{slot_name} 必須為長度 4 的陣列")

    return cfg


def resolve_project_root() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def load_settings(custom_path: str = None) -> tuple[dict, str]:
    root = resolve_project_root()
    candidates = []
    if custom_path:
        candidates.append(custom_path)
    candidates.extend([
        os.path.join(root, "config", "settings.json"),
        os.path.join(os.getcwd(), "config", "settings.json"),
        os.path.join(root, "settings.json"),
    ])

    chosen_path = candidates[0]
    for path in candidates:
        if os.path.exists(path):
            chosen_path = path
            break

    merged = copy.deepcopy(DEFAULT_SETTINGS)
    if os.path.exists(chosen_path):
        try:
            with open(chosen_path, "r", encoding="utf-8") as f:
                user_data = json.load(f)
            merged = _deep_merge(DEFAULT_SETTINGS, user_data)
        except Exception as exc:
            print(f"[警告] 讀取設定檔失敗 ({chosen_path})，改用內建預設值：{exc}", flush=True)
            merged = copy.deepcopy(DEFAULT_SETTINGS)

    validated = _validate_settings(merged)
    return validated, chosen_path
