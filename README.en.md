# MyScreenDraw

> 中文文档：[README.md](README.md)

MyScreenDraw is an open-source annotation, whiteboard, and classroom toolkit for Windows classroom touch displays. It can draw over slides, browsers, and desktop applications, or switch to a multi-page whiteboard for board work, imported material, and lesson exports.

Current version **v6.3.0** is the stable release, published on **October 29, 2026** on GitHub and GitCode. Both platforms provide the same Windows x64 portable ZIP, SHA-256 checksum, and Ed25519-signed update descriptor.

## Download and install

- [GitHub v6.3.0 release](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.3.0)
- [GitHub Windows x64 portable ZIP](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.3.0/MyScreenDraw-v6.3.0-windows-x64.zip)
- [GitCode Windows x64 portable ZIP](https://api.gitcode.com/api/v5/repos/wcr20140908/MyScreenDraw/releases/v6.3.0/attach_files/MyScreenDraw-v6.3.0-windows-x64.zip/download)
- [GitHub SHA-256 checksum](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.3.0/MyScreenDraw-v6.3.0-windows-x64.zip.sha256)

Do not download GitHub's automatically generated **Source code** archives or treat a repository ZIP as the runnable application.

1. Extract the complete portable ZIP into a new directory where the current user has write access, such as `D:\Apps\MyScreenDraw-6.3.0`.
2. Keep `MyScreenDraw.exe` beside the `_internal` directory, then run `MyScreenDraw.exe`.
3. Do not run the app inside the ZIP or place it in a protected directory such as `C:\Program Files`.

The stable package does not require a separate Python installation. The Windows EXE is not Authenticode-signed. The Ed25519 update descriptor verifies update metadata and package contents; it is not a Windows code signature.

## Quick start

- Choose **Annotation** to use the pen, fountain pen, brush, calligraphy pen, pencil, crayon, chalk, neon, dashed, rainbow, arrow, highlighter, or laser pointer over the current screen.
- Switch to **Whiteboard** for multiple pages, black/white board styles, infinite-board navigation, and PNG/PDF/SVG/EPS export.
- File tools can save and open projects and import images or PDFs. Projects preserve pages, ink, text, formulas, views, and embedded media.
- Classroom tools include rulers, set squares, a protractor, random name picker, timer, magnifier, spotlight, and multi-mode calculator.
- The built-in teaching center provides offline practice in a separate application-owned environment. It is not an operating-system sandbox and does not prove compatibility with your physical touchscreen or classroom setup.

Press **F12** or the toolbar close button to hide the interface to the system tray. The process keeps running. Click the tray icon to restore it; use **Exit** from the tray menu and handle the save confirmation to quit completely.

Detailed operation, backup, upgrade, and troubleshooting guidance is available in the [user guide (Chinese)](docs/user-guide.md). Version history is in the [changelog](CHANGELOG.md) and [v6.3.0 release notes](release-notes-v6.3.0.md).

## Data and privacy

MyScreenDraw does not require an account and does not upload projects, board work, rosters, or local logs to a project server. A normal portable run stores data beside the application:

- `data/`: settings, roster, autosaves, teaching progress, and local diagnostics;
- `exports/`: default export output;
- separately saved `.msd` / `.json` files: user projects.

When update checks are enabled, a normal startup performs one asynchronous check immediately after settings load, then checks every 24 hours. Checks, release notes, and downloads use the selected GitHub or GitCode source; release metadata is requested from `api.github.com` or `api.gitcode.com`, respectively. The service can see ordinary HTTPS network information such as the IP address, but the application does not include classroom content, rosters, or logs in the request. Download and installation each require confirmation and never happen silently.

Enabling “Start with Windows” writes or repairs the `MyScreenDraw` value under the current user's `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` key. Disabling it removes that value; the app does not write to `HKLM`.

**The v6.3.0 local files `data/events.jsonl` and `data/app.log` may contain names, filenames or paths, and exception text.** Unreleased source work is tightening diagnostic redaction, but it does not retroactively change the published v6.3.0 package or old log files. Treat old logs as sensitive: do not attach them directly to a public issue or distribute them with projects or rosters. See the [security policy](SECURITY.md).

Before upgrading, moving the app, or changing computers, quit completely and back up `data/`, `exports/`, and projects saved elsewhere. Do not let two versions write to the same data directory.

## Updates

v6.3.0 supports GitHub and GitCode update sources; GitHub is the default. A newer release adds an indicator to the Settings button. Changing sources does not upload or migrate classroom data.

The client verifies the signed update descriptor, ZIP size and SHA-256, EXE SHA-256, source commit, archive safety, and installation manifest. The v6.3.0 files published on both platforms are byte-identical.

The official validation covered Windows 10 x64 offscreen and frozen-package paths. It did not cover every Windows 11 system, physical classroom touchscreen, mixed-DPI multi-monitor arrangement, audible classroom environment, or long-running lesson. See the [v6.3.0 validation record](docs/release-validation-6.3.0.md).

## Help and development

- Usage and troubleshooting: [user guide (Chinese)](docs/user-guide.md)
- Unreleased work and evidence boundaries: [development status (Chinese)](docs/development-status.md)
- Bugs and feature requests: [GitHub Issues](https://github.com/wcr20140908/MyScreenDraw/issues)
- Security reports: [security policy](SECURITY.md)
- Development: [contributing guide](CONTRIBUTING.md), [architecture](docs/architecture.md), and [testing](docs/testing.md)

Keyboard-shortcut and accessibility work currently consists of research only. Complete keyboard navigation and shortcut accessibility have not been implemented or released. The published meaning of F12 is only “hide to the system tray.”

## License

MyScreenDraw is released under the [GNU GPL v3 or later](LICENSE). Third-party components and licenses are listed in [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
