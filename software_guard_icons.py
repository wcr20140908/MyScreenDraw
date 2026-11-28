# SPDX-License-Identifier: GPL-3.0-or-later
"""Local software icons: installed resources first, bundled product marks second."""
from functools import lru_cache
import ntpath
import os
from pathlib import Path
import re
import sys

from PyQt6.QtCore import QFileInfo
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QFileIconProvider
from software_guard import TARGETS

ICON_FILES = {
    "seewo_whiteboard5": "easinote.png",
    "seewo_whiteboard3": "easinote3.png",
    "seewo_light_whiteboard": "easinote3c.png",
    "seewo_whiteboard5c": "easinote5c.png",
    "seewo_camera": "easicamera.png",
    "seewo_pinco": "seewopinco.png",
    "seewo_ppt": "ppttools.png",
    "desktop_annotation": "seewo2annotation.png",
    "hite_touch_pro": "hiteboard.png",
    "hite_light_board": "hitelightboard.png",
    "hite_annotation": "hiteannotation.png",
    "amdox_whiteboard": "admoxwhiteboard.png",
    "amdox_booth": "admoxbooth.png",
    "maxhub_whiteboard": "maxhubwhiteboard.png",
    "yiyun_visual_presenter": "yiyunvisualpresenter.png",
    "vcom_teach": "vcomyoujiao.png",
    "wx_board": "whiteboard.png",
    "qpoint": "whiteboard.png",
    "microsoft_whiteboard": "whiteboard.png",
}


def icon_directory():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets/software_guard"


def _icon_path(value):
    if not isinstance(value, str):
        return None
    value = os.path.expandvars(value.strip())
    quoted = re.match(r'^"([^"\n]+)"(?:,\s*-?\d+)?$', value)
    value = quoted.group(1) if quoted else re.sub(r",\s*-?\d+$", "", value)
    drive, rest = ntpath.splitdrive(value)
    if len(drive) != 2 or drive[1] != ":" or not rest.startswith(("\\", "/")):
        return None
    if ntpath.basename(value).casefold() not in {name for target in TARGETS for name in target.executables}:
        return None
    return value


@lru_cache(maxsize=1)
def installed_icon_paths():
    """Read registered local app icons; never scan or launch a process."""
    if os.name != "nt":
        return {}
    import winreg
    result = {}
    names = {name for target in TARGETS for name in target.executables}
    views = (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in views:
            access = winreg.KEY_READ | view
            for name in names:
                try:
                    with winreg.OpenKey(hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + name, 0, access) as key:
                        value = winreg.QueryValueEx(key, "")[0]
                    path = _icon_path(value)
                    if path:
                        result.setdefault(name, path)
                except OSError:
                    pass
            try:
                with winreg.OpenKey(hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall", 0, access) as root:
                    for index in range(min(winreg.QueryInfoKey(root)[0], 2048)):
                        try:
                            with winreg.OpenKey(root, winreg.EnumKey(root, index)) as key:
                                path = _icon_path(winreg.QueryValueEx(key, "DisplayIcon")[0])
                            if path:
                                result.setdefault(ntpath.basename(path).casefold(), path)
                        except OSError:
                            continue
            except OSError:
                pass
    return result


def software_icon(target):
    paths = installed_icon_paths()
    for executable in target.executables:
        path = paths.get(executable)
        if path and Path(path).is_file():
            icon = QFileIconProvider().icon(QFileInfo(path))
            if not icon.isNull():
                return icon
    name = ICON_FILES.get(target.id)
    if name:
        icon = QIcon(str(icon_directory() / name))
        if not icon.isNull():
            return icon
    return QIcon(str(icon_directory() / "whiteboard.png"))
