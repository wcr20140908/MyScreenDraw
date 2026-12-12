# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the selected, saved ClassIsland profile without modifying its installation."""
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath

from classisland_schedule import MAX_PROFILE_BYTES, ScheduleProfile, parse_profile


class CaptureError(ValueError):
    """Static error codes only; paths and schedule contents stay out of logs."""


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CaptureError("invalid_settings")
        result[key] = value
    return result


def _read(path):
    try:
        for part in (path, *path.parents):
            if part.exists() and (part.is_symlink() or getattr(part.lstat(), "st_file_attributes", 0) & 0x400):
                raise CaptureError("linked_source")
        with path.open("rb") as stream:
            data = stream.read(MAX_PROFILE_BYTES + 1)
        if len(data) > MAX_PROFILE_BYTES:
            raise CaptureError("source_too_large")
        return data
    except OSError:
        raise CaptureError("source_unreadable") from None


def _json(data):
    try:
        result = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs)
        if not isinstance(result, dict):
            raise ValueError
        return result
    except (ValueError, UnicodeError, RecursionError):
        raise CaptureError("invalid_settings") from None


@dataclass(frozen=True, repr=False)
class CapturedProfile:
    data_dir: Path
    profile_path: Path
    profile: ScheduleProfile
    stamp: str = field(repr=False)
    management_settings: tuple[Path, ...] = field(default=(), repr=False)


def _capture_data_dir(root, management_settings=()):
    root = Path(root).absolute()
    settings_bytes = _read(root / "Settings.json")
    settings = _json(settings_bytes)
    # Managed schedules merge several files in memory. A single saved file is
    # insufficient to claim that merged state; leave manual import available.
    management_paths = [root / relative for relative in
        ("ManagementPreset.json", "Management/Settings.json", "Config/Management/Settings.json")]
    for path in (*management_paths, *management_settings):
        if path.exists() and _json(_read(path)).get("IsManagementEnabled", False) is not False:
            raise CaptureError("managed_profile")
    name = settings.get("SelectedProfile")
    if (not isinstance(name, str) or not name or len(name) > 240
            or PureWindowsPath(name).name != name or Path(name).name != name
            or any(c in name for c in '\\/:\x00') or not name.lower().endswith(".json")
            or name.casefold() == "_management-profile.json" or name.rstrip(" .") != name):
        raise CaptureError("invalid_selected_profile")
    path = root / "Profiles" / name
    payload = _read(path)
    try:
        profile = parse_profile(payload)
    except ValueError:
        raise CaptureError("invalid_profile") from None
    if _read(root / "Settings.json") != settings_bytes or _read(path) != payload:
        raise CaptureError("source_changed")
    stamp = hashlib.sha256(settings_bytes + b"\0" + payload).hexdigest()
    return CapturedProfile(root, path, profile, stamp, tuple(management_settings))


def capture_installation(location, *, management_settings=()):
    """Accept an explicitly chosen app/data folder or a discovered executable."""
    root = Path(location).absolute()
    if root.is_file():
        root = root.parent
    candidates = [root, root / "data"]
    if root.name.startswith("app-"):
        candidates.append(root.parent / "data")
    # ClassIsland's installer package uses roaming AppData, unlike folder
    # packages. Only use that root with an explicit package marker; never
    # guess another installation's current profile from a global directory.
    marker = next((path for path in (root / 'PackageType', root.parent / 'PackageType')
                   if path.is_file()), None)
    if marker is not None:
        try:
            package_type = _read(marker).decode('utf-8-sig').strip()
        except UnicodeError:
            raise CaptureError('invalid_settings') from None
        if package_type in ('installer', 'msix'):
            roaming = os.environ.get('APPDATA')
            if not roaming:
                raise CaptureError('source_not_found')
            candidates = [Path(roaming) / 'ClassIsland' / 'Data']
    found = [path for path in candidates if (path / "Settings.json").is_file()]
    if len(found) != 1:
        raise CaptureError("ambiguous_source" if found else "source_not_found")
    return _capture_data_dir(found[0], management_settings)


def revalidate_capture(capture):
    fresh = _capture_data_dir(capture.data_dir, capture.management_settings)
    if fresh.stamp != capture.stamp or fresh.profile_path != capture.profile_path:
        raise CaptureError("source_changed")
    return fresh.profile


def running_installations():
    """Query only same-user/session ClassIsland processes, with read-only handles."""
    if os.name != "nt":
        return ()
    from software_guard import WindowsProcessAdapter, NativeProcessError
    adapter = WindowsProcessAdapter(match_process_names=True)
    current = adapter.current_principal()
    paths = set()
    for pid in adapter.candidate_pids({"classisland.exe", "classisland.desktop.exe"}):
        try:
            process = adapter.read_process(pid)
            if (process.user_sid, process.session_id) == (current.user_sid, current.session_id):
                paths.add(process.image_path)
        except NativeProcessError:
            continue
    return tuple(sorted(paths))


def capture_current_profiles():
    installations = running_installations()
    if not installations:
        raise CaptureError("not_running")
    found = {}
    for installation in installations:
        captured = capture_installation(installation, management_settings=user_management_settings())
        found[captured.data_dir] = captured
    return tuple(found.values())


def user_management_settings():
    """Only the upstream public enable switch; never read managed credentials."""
    directory = os.environ.get('LOCALAPPDATA')
    return (Path(directory) / 'ClassIsland/Management/Settings.json',) if directory else ()
