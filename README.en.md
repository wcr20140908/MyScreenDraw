# MyScreenDraw

> 中文文档：[README.md](README.md)

MyScreenDraw is an open-source annotation, whiteboard, and classroom toolkit for Windows classroom touch displays. It can draw over slides, browsers, and desktop applications, or switch to a multi-page whiteboard for board work, imported material, and lesson exports.

Current version **v6.5.0-beta.2** (preview) improves image annotation, the dual whiteboard, pen shapes and the three-language interface. Images and ink share the full-screen canvas and transform together. Click Clear to remove annotations; hold it to remove the background image. Switching to the whiteboard and back preserves the image page. Width buttons sit to the right of the slider, and both dual-board canvases reach the screen bottom. See the [Beta 2 notes](release-notes-v6.5.0-beta.2.md) and [trial guide](docs/beta2-tryout.md), in Chinese.

Choose **Preview** and either update source in settings, or download from [GitHub Beta 2](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.5.0-beta.2) or [GitCode releases](https://gitcode.com/wcr20140908/MyScreenDraw/releases). Both platforms use the same ZIP, SHA-256 checksum and Ed25519 update descriptor. Package hashes and acceptance results are in the [publication record](docs/beta2-publication-2026-12-20.md). The interface supports Simplified Chinese, Traditional Chinese and English.

Try the palm eraser and dual-whiteboard lessons under **Tools → Software tutorials → Feature practice**. Lessons use separate practice boards. For regular dual-board use, choose **Two students** at the bottom right of the whiteboard. See the [image and document-camera guide](docs/beta2-media-preview.md) for the new workflows.

The latest stable release, **v6.4.0**, is available on GitHub and GitCode. Download links below still point to this stable release. See the [6.4.0 release notes (Chinese)](release-notes-v6.4.0.md). Both platforms provide identical ZIP, SHA-256, and Ed25519 update descriptor files, verified through public downloads.

## What's new in 6.4.0

- PowerPoint gets compact icon toolbars on both sides, a single-column More menu, slide thumbnails from the page indicator, and progress for available animation steps. Slide annotations and whiteboard pages are managed separately.
- Settings now has four groups and 15 pages with a collapsible navigation column. Dialog dragging, tool-window order, duplicate screen keyboards, and text-editor cleanup have been fixed.
- New features include board backgrounds, optional handwriting recognition, capture of the currently saved ClassIsland profile, pre-class checks, up to three classroom preference profiles, save-status feedback, and sanitized support export.
- Six C14 tutorial chapters cover the new workflows. Calculator input and handwriting tutorial guidance have been corrected. OCR models require a separate component.

See the [current guide](docs/user-guide.md) for installation and usage, or the [6.4.0 quick start](docs/user-guide-6.4.0.md) if you are familiar with an earlier version. Both are in Chinese. This release completed an offscreen regression run across 244 files: 5,407 tests and 3,814 subtests passed, with 26 skips. Build, extraction, and startup/exit checks passed. The [documentation review](docs/documentation-audit-6.4.0-2026-11-28.md) lists the scope of this documentation update.

## Download and install

**Beta 2 trial:** [GitHub release](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.5.0-beta.2) · [GitHub Windows x64 ZIP](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.5.0-beta.2/MyScreenDraw-v6.5.0-beta.2-windows-x64.zip) · [GitCode Windows x64 ZIP](https://api.gitcode.com/api/v5/repos/wcr20140908/MyScreenDraw/releases/v6.5.0-beta.2/attach_files/MyScreenDraw-v6.5.0-beta.2-windows-x64.zip/download) · [SHA-256](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.5.0-beta.2/MyScreenDraw-v6.5.0-beta.2-windows-x64.zip.sha256). The links and instructions below are for the latest stable release.

- [GitHub v6.4.0 release](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.4.0)
- [GitHub Windows x64 portable ZIP](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.4.0/MyScreenDraw-v6.4.0-windows-x64.zip)
- [GitCode Windows x64 portable ZIP](https://api.gitcode.com/api/v5/repos/wcr20140908/MyScreenDraw/releases/v6.4.0/attach_files/MyScreenDraw-v6.4.0-windows-x64.zip/download)
- [GitHub SHA-256 checksum](https://github.com/wcr20140908/MyScreenDraw/releases/download/v6.4.0/MyScreenDraw-v6.4.0-windows-x64.zip.sha256)

1. Extract the complete portable ZIP into a new directory where the current user has write access, such as `D:\Apps\MyScreenDraw-6.4.0`.
2. Keep `MyScreenDraw.exe` beside the `_internal` directory, then run `MyScreenDraw.exe`.
3. Do not run the app inside the ZIP or place it in a protected directory such as `C:\Program Files`.

The stable package does not require a separate Python installation. The Windows EXE is not Authenticode-signed.

## Quick start

- In the current development version, choose **Annotate → Soft pen** to write on the screen. Turn on **Speed-based width** under **Settings → Drawing** for thinner strokes as you write faster. Turn it off for a constant width. Save your color and width under **Settings → Pen presets → Soft pen**.
- **Annotate** also offers Fountain pen, Brush, Calligraphy, Pencil, Crayon, Chalk, Neon, Dashed, Rainbow, Arrow, Highlighter and Laser.
- Switch to **Whiteboard** for multiple pages, black/white board styles, infinite-board navigation, and PNG/PDF/SVG/EPS export.
- File tools can save and open projects and import images or PDFs. Projects preserve pages, ink, text, formulas, views, and embedded media.
- Classroom tools include rulers, set squares, a protractor, random name picker, timer, magnifier, spotlight, and multi-mode calculator.
- The built-in teaching center provides offline practice with separate boards, settings and progress in an application-owned environment.

Press **F12** or the toolbar close button to hide the interface to the system tray. The process keeps running. Click the tray icon to restore it; use **Exit** from the tray menu and handle the save confirmation to quit completely.

The [current user guide (Chinese)](docs/user-guide.md) covers 6.4.0. Users still running the older version can refer to the [6.3.0 guide](docs/user-guide-6.3.0.md). Version history is in the [changelog](CHANGELOG.md) and [6.4.0 release notes](release-notes-v6.4.0.md).

## Data and privacy

MyScreenDraw does not require an account and does not upload projects, board work, rosters, or local logs to a project server. A normal portable run stores data beside the application:

- `data/`: settings, roster, autosaves, teaching progress, and local diagnostics;
- `exports/`: default export output;
- separately saved `.msd` / `.json` files: user projects.

When update checks are enabled, a normal startup performs one asynchronous check immediately after settings load, then checks every 24 hours. Checks, release notes, and downloads use the selected GitHub or GitCode source; release metadata is requested from `api.github.com` or `api.gitcode.com`, respectively. The service can see ordinary HTTPS network information such as the IP address, but the application does not include classroom content, rosters, or logs in the request. Download and installation each require confirmation and never happen silently.

Enabling “Start with Windows” writes or repairs the `MyScreenDraw` value under the current user's `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` key. Disabling it removes that value; the app does not write to `HKLM`.

Version 6.4.0 implements diagnostic filtering, cleanup, and sanitized support export. These changes do not retroactively modify v6.3.0 or old log files. Treat old logs as sensitive; see the [security policy](SECURITY.md).

Handwriting recognition runs locally. Online component installation connects to the selected source and requires an available, compatible package that passes verification.

Before upgrading, moving the app, or changing computers, quit completely and back up `data/`, `exports/`, and projects saved elsewhere. Do not let two versions write to the same data directory.

## Updates

v6.4.0 supports GitHub and GitCode update sources; GitHub is the default. A newer release adds an indicator to the Settings button. Changing sources does not upload or migrate classroom data. The client verifies the signed update descriptor, ZIP size and SHA-256, EXE SHA-256, source commit, and archive manifest.

The v6.4.0 files published on both platforms are byte-identical. See the [6.4.0 publication and validation record](docs/release-publication-6.4.0-2026-11-28.md) for package, signature, and public download checks.

## Help and development

- Usage and troubleshooting: [user guide (Chinese)](docs/user-guide.md)
- Unreleased work and evidence boundaries: [development status (Chinese)](docs/development-status.md)
- Bugs and feature requests: [GitHub Issues](https://github.com/wcr20140908/MyScreenDraw/issues)
- Security reports: [security policy](SECURITY.md)
- Development: [contributing guide](CONTRIBUTING.md), [architecture](docs/architecture.md), and [testing](docs/testing.md)

Keyboard-shortcut and accessibility work currently consists of research only. Complete keyboard navigation and shortcut accessibility have not been implemented or released. The published meaning of F12 is only “hide to the system tray.”

## Acknowledgments

Thank you to the **[Linux.Do community](https://linux.do/)** for its open exchange of ideas and knowledge.

The following projects and their public documentation have informed MyScreenDraw's design, development, and research. We appreciate the work of their authors and maintainers:

| Project | Reference or contribution |
| --- | --- |
| [ClassIsland](https://github.com/ClassIsland/ClassIsland) and its documentation | Settings navigation, interactive tutorials, timetable profiles, classroom integration, and automation design |
| [ClassIsland-LiquidGlass](https://github.com/LYN-luyuan-code/ClassIsland-LiquidGlass) | Rounded lens and continuous refraction profile adapted under GPL-3.0; references for separate backdrop/content rendering and lighting |
| [Ink Canvas Artistry](https://github.com/InkCanvas/Ink-Canvas-Artistry) | References for screen annotation, PowerPoint integration, and conflicts between annotation applications |
| [InkCanvasForClass CE](https://github.com/InkCanvasForClass/community) | References for slide navigation, previews, per-slide ink, and process controls, plus recorded sources for some software identification icons |
| [Inkeys](https://github.com/Alan-CRL/Inkeys) | References for PowerPoint connections, navigation, annotation storage, and classroom interactions |
| [DesktopDrawpadBlocker](https://github.com/Alan-CRL/DesktopDrawpadBlocker) | Research into identifying classroom software windows and handling conflicts |
| [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | Design resources for panel colors, light/dark themes, contrast, and interaction |
| [PaddleOCR / PP-OCRv5](https://github.com/PaddlePaddle/PaddleOCR), [RapidOCR](https://github.com/RapidAI/RapidOCR), and [ONNX Runtime](https://github.com/microsoft/onnxruntime) | Models, integration, and inference support for optional local handwriting recognition |

We also thank the projects and products consulted when comparing approaches and researching future features:

- **Automation and classroom tools:** [SuperAutoIsland](https://github.com/lrsgzs/SuperAutoIsland), [Classroomscreen](https://classroomscreen.com/widgets/), [Lumio](https://support.smarttech.com/docs/software/lumio/en/about/about-lumio.cshtml), [Seewo Whiteboard](https://www.seewo.com/article/detail/2976), and [SeewoLink](https://e.seewo.com/product/seewolink).
- **Mathematics and science:** [GeoGebra](https://geogebra.github.io/docs/manual/en/3D_Graphics_View/), [Desmos](https://www.desmos.com/api/v1.11/docs/index.html), and [PhET](https://phet.colorado.edu/en/help-center/offline).
- **Handwriting recognition approaches:** [TrOCR / UniLM](https://github.com/microsoft/unilm), [Tesseract](https://tesseract-ocr.github.io/tessdoc/), [HunyuanOCR](https://github.com/Tencent-Hunyuan/HunyuanOCR), [MyScript](https://developer.myscript.com/), [Google ML Kit Digital Ink](https://developers.google.com/ml-kit/vision/digital-ink-recognition), [Baidu Handwriting OCR](https://ai.baidu.com/ai-doc/OCR/hk3h7y2qq), [Azure Document Intelligence](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/read), and [Tencent Cloud Handwriting OCR](https://cloud.tencent.com/document/api/866/36212).
- **Interface and rendering resources:** Microsoft's [Mica](https://learn.microsoft.com/en-us/windows/apps/design/style/mica) and [Acrylic](https://learn.microsoft.com/en-us/windows/apps/design/style/acrylic), [Apple Materials](https://developer.apple.com/design/human-interface-guidelines/materials), and [Qt Quick 3D](https://doc.qt.io/qt-6/qtquick3d-intro-example.html).
- **Liquid glass research:** [Apple Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/), [Kyant Backdrop](https://github.com/Kyant0/AndroidLiquidGlass), [LiquidGlassAvaloniaUI](https://github.com/KaranocaVe/LiquidGlassAvaloniaUI), and [shuding/liquid-glass](https://github.com/shuding/liquid-glass).

Repository records describe the scope of each reference, dependency, and resource attribution. See [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt) for component notices and the icon [NOTICE](assets/software_guard/NOTICE.md) for recorded sources. Product names and marks belong to their respective owners.

## License

MyScreenDraw is released under the [GNU GPL v3 or later](LICENSE). Third-party components and licenses are listed in [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
