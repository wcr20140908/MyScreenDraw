# SPDX-License-Identifier: GPL-3.0-or-later
"""Three bounded local profiles of classroom preferences, not documents/accounts."""
from copy import deepcopy
import json
import math
import re
from pathlib import Path
from persistence import atomic_write_json
from toolbar_layout import normalize_layout
from palm_eraser import normalize_preferences as normalize_palm_preferences

MAX_BYTES = 65536
MAX_PROFILES = 3
PEN_STYLES = frozenset("pen fountain brush calligraphy pencil crayon chalk neon dashed rainbow arrow".split())
ENUMS = {"theme": {"light", "dark"}, "color_scheme": {"classic", "graphite_teal", "slate_blue", "warm_indigo"}, "pen_style": PEN_STYLES, "board_style": {"WHITE", "BLACK"}, "orientation": {"portrait", "landscape"}, "eraser_type": {"CIRCLE", "STROKE"}}
ENUMS["toolbar_material"] = {"frost", "mica", "liquid"}
RANGES = {"pen_width": (1,40), "eraser_size": (1,200), "marker_width": (1,80), "marker_alpha_pct": (10,90), "laser_width": (1,40), "calligraphy_angle": (0,180), "timer_alarm_volume": (0,100), "text_font_size": (8,200), "ui_opacity": (20,100)}
BOOLEANS = {"smart_shapes", "smart_multitouch", "speed_width", "whiteboard_auto_pen", "submenu_animations_enabled"}
COLORS = {"pen_color", "marker_color", "laser_color"}


def normalize_settings(value):
    if not isinstance(value, dict):
        return {}
    result = {}
    for key, allowed in ENUMS.items():
        item = value.get(key)
        if isinstance(item, str) and item in allowed:
            result[key] = item
    for key, (minimum, maximum) in RANGES.items():
        item = value.get(key)
        if isinstance(item, (int, float)) and not isinstance(item, bool) and minimum <= item <= maximum and math.isfinite(item) and item == int(item):
            result[key] = int(item)
    for key in BOOLEANS:
        if isinstance(value.get(key), bool):
            result[key] = value[key]
    for key in COLORS:
        if isinstance(value.get(key), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value[key]):
            result[key] = value[key].lower()
    if isinstance(value.get("toolbar_layout"), dict):
        result["toolbar_layout"] = normalize_layout(value["toolbar_layout"])
    if isinstance(value.get("palm_eraser"), dict):
        result["palm_eraser"] = normalize_palm_preferences(value["palm_eraser"])
    if isinstance(value.get("pen_profiles"), dict):
        profiles = {}
        for style, item in value["pen_profiles"].items():
            if style not in PEN_STYLES or not isinstance(item, dict):
                continue
            clean = normalize_settings({"pen_color": item.get("color"), "pen_width": item.get("width"), "speed_width": item.get("speed_width")})
            profile = {target: clean[source] for source,target in (("pen_color", "color"), ("pen_width", "width"), ("speed_width", "speed_width")) if source in clean}
            if profile:
                profiles[style] = profile
        result["pen_profiles"] = profiles
    return result


def normalize_document(value):
    # Legacy v0 is a bare list. A future version must not be silently downgraded.
    if isinstance(value, list):
        value = {"version": 1, "profiles": value}
    if not isinstance(value, dict) or type(value.get("version", 1)) is not int or value.get("version", 1) != 1:
        raise ValueError("Unsupported class profile version")
    profiles = value.get("profiles")
    if not isinstance(profiles, list) or len(profiles) > MAX_PROFILES:
        raise ValueError("At most three profiles are supported")
    result, names = [], set()
    for item in profiles:
        if not isinstance(item, dict):
            raise ValueError("Invalid class profile")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80 or any(ord(c) < 32 for c in name):
            raise ValueError("Invalid class profile name")
        name = name.strip()
        if name in names:
            raise ValueError("Duplicate class profile name")
        names.add(name)
        result.append({"name": name, "settings": normalize_settings(item.get("settings"))})
    return {"version": 1, "profiles": result}


def read_profiles(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES+1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Class profile file is too large")
        return normalize_document(json.loads(raw.decode("utf-8-sig")))
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid class profile JSON") from exc


def write_profiles(path, value):
    data = normalize_document(value)
    if len(json.dumps(data, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
        raise ValueError("Class profile file is too large")
    atomic_write_json(str(path), data)


def differences(current, target):
    before, after = normalize_settings(current), normalize_settings(target)
    return {key: (deepcopy(before.get(key)), deepcopy(value)) for key,value in after.items() if before.get(key) != value}
