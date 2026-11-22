# Progress — 6.1.0

## 2026-10-05
- Started from clean 6.0.1 checkout; inspected modules, tests and project persistence structure.
- Prior goal turn classification: initial implementation turn; no previous goal work to assume.
- Chosen incremental design recorded in task_plan.md; autonomous execution per user direction, no real-screen checks.
- Confirmed/RED: tests/test_document_safety_610.py reproduced save-after-exit (1 instead of 2 pages), restore dropping pages, missing dirty detection, and open without confirmation.
- Implemented main.py fixes: document pages retained independent of whiteboard mode; modal Save/Discard/Cancel guard on open and update; revision-based signatures and serialized-page cache; page navigation does not dirty content; restored work remains unsaved.
- GREEN: QT_QPA_PLATFORM=offscreen python -m pytest tests/test_document_safety_610.py -q --disable-warnings --maxfail=3 => 9 passed in 1.70s.
- Persistence child completed/closed: persistence.py + tests/test_persistence_610.py; project-specific bounded/validated atomic writers, valid image decoding, page identity/name validation. Agent reports 79 passed + 21 subtests on focused suite. Main integration and reviewer verification still pending.
- Known follow-up: tests/test_images_in_project.py uses an invalid PNG-header-only fixture for an expected valid image; replace with real PNG, preserve new rejection coverage.
- First edit script failed an assertion because PowerShell stdin used ASCII; no source was written. Set OutputEncoding=UTF8, reapplied successfully.
- Full ORIGINAL baseline remains LIVE: exec session 7236, last poll during user status request (past 93%, no final summary). Re-poll this same handle; do not restart merely because slow.
- Work remaining includes background autosave/preview/settings, streaming exports/PDF pages, page actions/thumbnail caching, stroke benchmarks/caches, monitor/audio preferences, release verification/publish. Goal is active, not complete.

## 2026-10-05 continued implementation
- Original full baseline completed: 1387 passed, 11 skipped, 1200 subtests in 902.55s (session 7236).
- Integrated validated project/autosave atomic writers, replaced fake PNG fixture with real image. Focused document/persistence/autosave/updater run: 86 passed, 8 subtests in 5.37s.
- Implemented background single-flight autosave with revision-keyed serialization, snapshot immutability, failure retry, generation guard, shutdown drain and redundant config-write avoidance.
- Added page duplicate/rename/reorder controls, stable metadata, internal drag-drop model reordering and visible-first bounded thumbnail caching.
- Combined persistence/project/text/autosave/page/lifecycle regression run: 250 passed, 142 subtests in 42.37s (session 50956).
- Added autosave interval settings, copy placement preference, selected-monitor/hotplug fallback and per-alarm PCM volume. Alarm no longer changes Windows system volume.
- Preferences regression exposed custom interval reverting to preset; fixed sync feedback. Update tests now distinguish install Yes from unsaved-content Save and retain mutation-test coverage. Verified: 116 passed, 13 subtests in 21.11s (session 40728).
- Added compression/extension mismatch reader regression; observed BadGzipFile before implementing magic-byte detection.
- Streaming export child still active; PNG/PDF integration, transactional PDF page import, recovery preview, stroke cache/benchmarks and final release still outstanding. All Qt runs use offscreen.

## 2026-10-05 export/import/recovery/cache checkpoint
- Compression-by-magic fix verified: 54 passed, 17 subtests in 1.70s (persistence_610 + persistence_safety).
- Export child received/reviewed/closed. Engine uses one rendered bitmap at a time; PNG atomic per page, PDF validated before commit; partial PDF is explicitly separate, original page numbers retained. Optional QtPdf import cannot break PNG or startup.
- Integrated application-modal progress/cancel and explicit incomplete-export modal; SVG/EPS now use atomic per-page files and read-back checks too. Desktop progress is hidden while the existing capture path runs; tests mock capture and never grab real screens.
- PDF import now stages bounded pages then appends independent board pages; cancel/null/render failures leave prior content/selection/history unchanged. Per-batch pixel budget and maximum-page limits apply. Legacy batch-on-one-page tests replaced by stronger actual-widget independent-page coverage.
- Export/import/media/vector regression checkpoint: 71 passed in 4.09s. Includes real PNG/PDF/SVG/EPS outputs and real PDF-to-project reopen.
- Recovery child received/reviewed/closed; integrated lazy validated older-version selection, collapsed advanced options, per-page previews, safe cancellation. Added all 8 language strings. Fixed serialized text-only page rendering while integrating previews.
- Recovery + stroke cache focused checkpoint: 40 passed in 3.18s.
- BEFORE caching, recorded reproducible offscreen benchmark: 120 grouped strokes / 21,600 segments. Cold 232.020 ms; warm full 219.486; warm clipped 95.778; all bounds 386.955; active append frame 97.616.
- Added current-page stroke geometry/bounds cache, append-only incremental path extension, original renderer reference for pixel equivalence, in-place mutation invalidation and selection-bound caching. All 12 pen/marker variants tested with and without clips; transform/undo/erase/list replacement checks included.
- AFTER caching (same script): cold 346.883 ms; warm full 131.205; warm clipped 0.426; all bounds 0.423; active append frame 0.313. Cold build is slower; this tradeoff is explicitly retained in validation notes rather than hidden behind warm numbers.
- Repeated full-widget fixtures exposed native Qt access violations during later constructors when old trees were merely hidden. Changed fixture teardown to stop/drain/join/delete owned Qt trees on the main thread; 28 cache cases then passed, followed by 72 combined cases in 7.43s.
- Full checkpoint session 18683 was intentionally terminated after identifying a legacy restart simulation awaiting a new unsaved-content modal. Updated test to explicitly discard its deliberate canvas clearing; beta5 suite: 20 passed, 1 skipped in 2.13s.
- Full checkpoint session 30518 is RUNNING with faulthandler_timeout=90. This is not final release evidence; recovery integration and subsequent audit changes need latest-source verification.
- Sole active agent Galileo (01a10c9a-3ba5-7150-9001-698b437b7d0c) audits mutation/cache paths and may only write tests/test_mutation_audit_610.py. No build, version bump, commit or publication yet.

## 2026-10-05 finalization preparation
- Mutation audit found a real coalesced-angle persistence bug: `push_undo` marks the first adjustment before mutation, but a coalesced second adjustment skipped revision invalidation. Reproduced RED, then mark after updating p2; 36 mutation/cache/async cases passed. Audit agent closed; no child remains active.
- Full checkpoint 30518 completed early at 3 failures/5 errors/1188 passes/11 skips/1208 subtests in 270.07s. One failure was the now-fixed angle regression; seven source-introspection checks read shifted line numbers because source changed after that Python process imported main. Re-ran updater/settings on stable source: 85 passed, 13 subtests in 9.22s. Do not count the interrupted-source checkpoint as final evidence.
- Version.py, Windows resources, build/publish guards and version assertions bumped to 6.1.0. READMEs/CHANGELOG clearly mark verification in progress and retain the actual published 6.0.1 download links until publication.
- Version/build/angle focused tests: 24 passed, 109 subtests in 17.60s.
- Started clean release build session 66876; source inputs are frozen while its full test gate and package steps run. No edits to application/build inputs during this run.
- Added opt-in tests/verify_document_release_610.py for two real packaged restore/autosave/reopen rounds using isolated synthetic 3-page documents and offscreen Qt. It does not capture screens or send pointer/keyboard input; normal-startup autostart guard is preserved.
- Confirmed the configured GitHub credential helper has repository push permission; no credential printed, saved or copied to source. No public changes made yet.

- Clean build session 66876 correctly refused packaging: 272 settings-upgrade cases failed the same deliberate audit guard (`set(collect_settings()) == FIELDS`) because the four new settings had not yet been added to its fixed field list; 1196 other cases passed, 7 skipped, 1208 subtests passed in 477.00s. No PyInstaller artifact was produced by that run.
- Extended that audit rather than weakening it: added autosave_interval_seconds, annotation_screen, timer_alarm_volume and page_copy_placement to both FIELDS and nondefault rich settings. Its existing fresh-start and per-field corrupt-sibling cases now exercise all four additions. Focused session 62200 is running before a clean build retry.

## 2026-10-06 resume
- Previous goal turn classified as progress (source changes, regression proofs and build gate work), not a blocked turn.
- Revalidated interrupted build: prior session 33207 is unknown; no Python/PyInstaller/MyScreenDraw process remains; build contains only release-source.json, dist and 6.1.0 archives/receipt are absent. No completed build can be claimed.
- Started fresh frozen-source build session 14123 with durable log .ccgui/release610-build-20261006-095005.log. Source inputs remain unchanged while it runs.
- Final read-only requirement audit delegated to sole sol child Herschel (01a10ee7-d4fb-7e72-a5b1-1403d265d385); no other child active.
- Settings-upgrade audit session 62200 completed: 288 passed in 151.16s.
- Rendered synthetic offscreen preferences/recovery/page-list widgets to private .ccgui PNGs. Initial offscreen font backend renders missing-glyph boxes; re-render with explicitly loaded local system fonts before assessing text layout. No desktop capture or real-screen input.

- Synthetic widget visual review repeated with Microsoft YaHei/Segoe UI loaded from existing Windows font files only inside the offscreen test process. Chinese labels, interval warning, monitor choice, volume slider and collapsed/expanded recovery controls are readable; no text overlap observed in those renders. Private images remain under ignored .ccgui; no screenshots of the desktop or user data.

- Final read-only sol audit completed and child closed. It matched every functional requirement to implementation and focused tests, found no concrete remaining defect, and explicitly left full-suite/package/publication gates pending. No child agent remains active.

- At 2026-10-06 09:58 (+08:00), release test process 12908 was confirmed live: CPU rose from 351.8125 s to 354.84375 s across 3 s, with ~626 MiB working set. Build session 14123 is actively testing, not a stale wait or a reason to restart; latest visible progress was 76%, no failures reported.
- Remote fetch succeeded; local HEAD and origin/main both remain 7c270d76deb62507e76c892eeffa53abcfb82e33. No remote modifications or release publication yet.

## 2026-10-06 changed test authorization and successful build
- Latest explicit user instruction now requests extensive real-screen testing; this overrides the earlier offscreen-only wording still present in the quoted original goal. Keep isolated synthetic data, private screenshots and owned-window input; do not change Windows primary display or user project/config data.
- Build session 14123 FINISHED with exit 0. Full frozen-source gate: 1484 passed, 7 skipped, 1208 subtests in 894.18 s. PyInstaller, staging offscreen UI smoke, ZIP validation/full extraction comparison and extracted offscreen UI smoke all passed; acceptance receipt sealed.
- Artifact MyScreenDraw-v6.1.0-windows-x64.zip SHA256 b5613d7aa0f7088f0b064f7e97f26cbd2e5f1d5af4a8d325dfbbc62a68ad6e97; EXE SHA256 04e56dcbc604a88f5408aea86fd6c879ec268e8f13c155c60e65a8510119e92b; accepted source hash df896efc0f360b65aff4cf7ef566c8f628166d2205868dd0f527cdd064a54433.
- Started isolated frozen document reopen session 65956 (build/document-reopen-610) and updater restart session 56066 (build/restart-verify-610). Both are offscreen, separate directories and exact-owned-process cleanup.
- Sole sol child Ohm (01a10ef8-4531-7783-92fa-2a2cfeec9e61) implements ONLY tests/real_release_610.py. It must not run real UI or edit production. Parent reviews and executes native tests serially; publication still pending.

- Frozen document verifier 65956 passed both restore -> asynchronous autosave -> next-process reopen rounds: three pages, page IDs/names/ink/text/images, current_page=1 and whiteboard hidden all retained. New interval/copy/volume preferences persisted.
- Frozen updater verifier 56066 passed current-updater transaction from 6.0.1 package to 6.1.0, automatic restart and manual reopen in an isolated path; four synthetic private files and five preferences retained. It does not claim retroactive repair of old embedded update code. Evidence JSONs are under build/document-reopen-610 and build/restart-verify-610.
- Native acceptance dark-theme run started as session 53442 through tests/run_real_acceptance_isolated.py: it isolates paths before importing legacy probes, suppresses update network requests, verifies target process before mouse down, restores cursor and drains autosave before fixture cleanup. Evidence is private under .ccgui/real610-dark-20261006.

- Native Windows dark and light release scenarios each PASSED 102/102 checks (sessions 53442 and 50412, exit 0). Real mouse actions covered portrait/landscape dragging/collapse, every pen style, page add/delete/cancel, scrolling settings/preset controls, page-first-contact pen restoration, mode changes, hiding/tray and layout. Private screenshots were visually inspected. Qt external-WM_DESTROY messages appeared only during test-owned tree teardown after acceptance completed; no runtime warnings were captured by the exercised UI checks.
- First native touch harness run: actual DrawingCanvas end-to-end multitouch passed, but generic probe had 1 failure/2 skips because it checked asynchronous events after only a tight processEvents loop. Diagnostic native runs proved TouchBegin/Update/End arrive after bounded event draining; no application defect established.
- Fixed test harness only: drain events between injected frames and wait boundedly for TouchEnd; use actual native client geometry (physical pixels, no title bar), and raise without resizing logical geometry on high DPI. Re-run passed 4/4 tests, zero skips; multiple contacts, per-stroke undo, no leaked pointer slots/timers, single-contact and repeated multi-contact paths covered. These are native Windows injected touches, not a claim of physical touchscreen hardware testing.
- Production inputs still match the accepted build; no application code changed during these extra native checks. New-feature native harness from Ohm remains pending review/execution.

## 2026-10-06 native new-feature testing found a real drag defect
- Ohm returned tests/real_release_610.py and was closed. Parent review corrected harness version-prefix assertion, QStyle import ordering, timer-driven native drag (Qt uses a nested QDrag loop), output directory uniqueness and cleanup/log-handler lifetime. No child remains active.
- Initial new-feature native run33614: 27/36 checks passed; recovery, unsaved Cancel/Discard, PDF success/incomplete/cancel dialogs and PDF import passed. Drag and combo checks failed. Diagnostic native events showed some harness targets were not visible: third thumbnail was offscreen, and nested preference controls had not been scrolled inside the viewport. No production combo defect established. Harness now uses visible hit-testable controls, centers scroll targets and allows popup animation to settle.
- Holding a real drag at the thumbnail viewport edge exercised autoscroll and exposed a PRODUCTION failure: after the custom document reorder rebuilt the list, inherited QListWidget.startDrag performed MoveAction source-row cleanup again. List count then differed from document count while cached order remained equal, and refresh_page_thumbnails dereferenced a missing item.
- Added three RED regressions for missing-view-row repair, stable dragged-page identity and avoiding Qt's default source deletion. All three failed before the fix.
- PRODUCTION FIX: PageListWidget owns its QDrag and resolves the dragged page by stable page_id, so Qt does not delete a fresh view row after custom reorder; thumbnail refresh rebuilds on count mismatch even when identity order is unchanged. Related document/page suites: 31 passed in 2.84s.
- IMPORTANT: main.py/page_list.py changed after the previously accepted build. The existing 6.1.0 ZIP/receipt is now STALE and MUST NOT be published. A clean latest-source build and packaged checks must run after native validation finishes.
- Native new-feature rerun45587 is active, private output .ccgui/real610-features-fixed-drag-20261006. Prior failed diagnostics remain private; neither test screenshots nor logs should be committed.

## 2026-10-06 — final native drag and light-theme acceptance
- Previous turn made progress: native dragMove/autoscroll repair and dark new-feature acceptance finished; no test/build process remained at resume (only unrelated Python services). Session45587 was an earlier failed attempt, not an active process.
- PageListWidget now uses generic QAbstractItemView drag enter/move housekeeping and explicitly accepts its own MoveAction insertion, avoiding QListView IconMode free-position filtering. Combined with owned QDrag and stable IDs, native edge drag scrolls 0→379, changes order and retains all three rows. Final focused page-management suite: 15 passed (previous turn evidence).
- Final native dark new-feature evidence: .ccgui/real610-features-final-dark-20261006/real-release-610.json, 37/37 true checks. Fresh native light run session32708 exited 0, 37/37 passed: .ccgui/real610-features-final-light-20261006/real-release-610.json. Qt external-WM_DESTROY diagnostics occurred only after runtime checks during owned-window teardown.
- Real drag driver uses a bounded Win32-only worker because Qt/OLE drag loops can starve QTimer callbacks; all Qt state/painting remains on the GUI thread. A steady edge hold is essential; artificial jitter resets autoscroll.
- Added .ccgui/ to .gitignore: private screenshot/fixture/diagnostic artifacts must not be committed. Latest-source clean rebuild is the next gate; obsolete pre-drag-fix ZIP remains unpublishable.
- Visual review of latest light recovery-expanded screenshot: older-version selection updates a clear page preview, history remains scrollable, recovery/decline controls visible. Light export-incomplete screenshot clearly reports 3/4 pages, original failed page 2, separately named partial PDF and details control; private temporary paths remain uncommitted.
- Latest-source build started as session13237; durable log .ccgui/release610-build-20261006-111006.log. No production/build inputs may change until this build seals its source receipt.
- Evidence summary helper initially assumed all check rows were dicts; legacy acceptance stores lists. Inspected each schema and corrected the read-only summary rather than altering any evidence.
- Bounded independent sol read-only review completed and child closed: no concrete critical/important defect found; drag ownership/autoscroll/identity repair and requirement-focused test mapping checked. Reviewer explicitly left latest-source build, frozen roundtrip/restart and public publication as gates, not cleared by review.
- Credential-pattern scan inspected 151 non-ignored repository files, found no credential patterns; .ccgui has no indexed files. Remote main remains 7c270d76deb62507e76c892eeffa53abcfb82e33; no remote v6.1.0 tag at this checkpoint.
- Further visual inspection: light settings shows custom interval (43 seconds), short-interval warning, all copy/monitor/volume labels and operative controls within the scrollable panel; reordered page rail retains Copy/Rename/Delete controls and selected-page border. Screenshots remain private.
- Anonymous remote-release lookup initially returned HTTP 403; diagnostic request then returned HTTP 404 with normal rate allowance. No v6.1.0 release was found; publication still must recheck atomically through create_release.ps1. No authentication data was printed or written.

## 2026-10-06 — final post-native-fix build
- Session13237 completed with BUILD_EXIT_CODE=0: 1488 passed, 7 skipped, 1208 subtests passed in 921.37 seconds. Clean PyInstaller build, staging smoke, ZIP validation, extracted-file equality and extracted smoke all passed. Log: .ccgui/release610-build-20261006-111006.log.
- Accepted ZIP SHA-256: 8c6c3b2fa048cb40884283b3d78ac1620c73af3d6842f01b46d6e15cc40ac81e; EXE SHA-256: 058477b3c7bd755c5fcce26a8d8c9bf2f3a6be7c65e98e42d18a263c0c6299e5; source SHA-256: e6f2711be79114f7c478c1ea8a8e15531ee31bb9e5beee5fdc22d9bddf7f5a27. This replaces the obsolete earlier build.
- Current frozen document/restart gates started sequentially as session21081, isolated/offscreen. Authenticated repository check confirms push permission and no existing v6.1.0 release; credentials stayed in memory.
- Frozen session21081 exited 0: two 3-page hidden-whiteboard restore/autosave/reopen rounds passed, including IDs/names/ink/text/images and three new preferences. Updater restart/reopen passed in 21.75s; four synthetic private files/five preferences retained.
- Additional real frozen-EXE export acceptance passed via ownership-checked Windows UI Automation InvokePattern (not source-widget hooks): entered whiteboard, generated/read/rendered 3-page PDF and decoded 3 PNGs. Desktop-mode export was separately one screenshot page, matching the on-screen mode hint. Private evidence .ccgui/frozen-exports-final-20261006/frozen-exports.json; helper session16373 ended exit0 and closed its owned process. Desktop capture output remains private/ignored.
- All local release gates now passed; next are clean commit/push, release publication, anonymous ZIP/checksum download and extracted smoke. No completion claim before public gates.
- Post-documentation release hygiene/artifact checks: 42 passed, 167 subtests passed in 7.46s. No owned MyScreenDraw.exe remains. Source inputs remain identical to the accepted build.
- Pre-commit staged diff reported one cosmetic extra blank line at export_pipeline.py EOF (line 255); retained the exact accepted production source rather than rebuilding for nonfunctional whitespace. Trailing-space/indent whitespace checks excluding this allowed blank-at-EOF rule pass; source receipt still matches.

## 2026-10-06 — publication and anonymous acceptance
- Committed/pushed all 56 intended files as bfd172c5d15546b7a8c4b0181d7821f55fe71646; clean-tree artifact/source/commit verification passed. No private evidence/runtime files were staged.
- First publish attempt stopped on GitHub HTTP422 for nonexistent v6.1.0 commit reference (script expects404); a diagnostic output wrapper then hit GBK encoding. Authoritative audit found no draft/release and no active publisher. Created and normally pushed an annotated v6.1.0 tag at the accepted commit, verified via GitHub API. A transient git ls-remote TLS failure did not cause a force push or duplicate creation.
- Rerun used UTF-8 parent output and redacted child capture; session58234 exited0 after draft asset upload/verification and publication. No source/build gate was altered.
- Anonymous public verification session73793 exited0: release page available; ZIP (39,900,831 bytes) and .sha256 downloaded without credentials/cookies; hashes, archive validation, all extracted files and public EXE offscreen smoke passed. Evidence build/public-release-610/public-verification.json.
- Final README links and migration examples now point to 6.1.0; CHANGELOG and acceptance matrix record publication. Production/build source is unchanged from the accepted release.
- Final documentation gate: 42 passed, 167 subtests passed in 7.27s; tracked-tree credential-pattern/private-path scan clean. Only six Markdown files changed after release; accepted source and public ZIP/EXE receipts still agree.


---

# 6.3.0 进度

2026-10-25：读取项目领域／工单／发布规则与国内分发调研；核对本地工作树和远端；保存本地凭据而未打印。开始真实平台接口与匿名访问核实。尚未修改更新器、提交、推送、构建或发布。

GitCode合成预发布上传和匿名GET已成功，69字节SHA一致；原测试附件已按官方API删除204。Release删除不支持（405）。Git删除自己创建标签的首个askpass认证未能供给密码，正在改用仅存在于子进程环境的Git HTTP Basic认证验证；不会把凭据写入远端URL或git配置。


## 2026-11-19 新增课堂工具批次（进行中）
已派唯一子代理修复白板几何，主代理读取两款批注软件及ClassIsland/手写研究证据并准备统一设计。此前本轮界面与笔迹热点回归为375项及77个子测试通过，不代表本批新增功能已实施。

LOGO固定40x40导致与主栏不齐，已恢复旧方向匹配尺寸且保留圆角修复；77项定向回归通过。白板几何代理已返回、审查与集成完成；原生实屏窗口无法被CUA枚举，未伪报交互通过，已关闭自有测试进程。用户再次授权并已派6.1 sol/xhigh独立实现software_guard及卡片UI，主线写集不重叠。


## 2026-11-21 — 文档检查点补齐（功能尚未整体验收）

本次补齐 [开发进度检查点](docs/development-progress-2026-11-21.md)，更新task_plan和早期验证记录，创建独立文档提交；不包含代码WIP或私有证据。本轮此前没有新文档commit，旧提交441edb3不能代替本轮进度。

入口错误默认配置窄范围迁移、背景默认线距放大与可调、逐页背景参数持久化和紧凑设置页已在代码接入。ClassIsland/OCR仍是独立模块，不能写成主程序功能完成。原生工具已能观察隔离窗口，但交互过程被中断且存在窗口/截图关联异常，没有实屏验收完成声明。提交前13个相关测试文件重跑为291通过、2失败（19.04秒）；软件保护原生目录/文件flag与_seek签名断言仍需核实，未隐藏失败。复现及具体测试名见开发进度检查点。

`gh`当前不在PATH，未读取/更新GitHub工单；未伪报同步。公开版本仍为6.3.0，未构建、发布、签名或移动标签。

## 2026-11-21 — 后续直接接入

用户明确禁止子代理和实屏测试，已停止这两种工作方式。ClassIsland与OCR已接入主程序，补齐私人课堂配置存储、课间边界验证、选中墨迹校正插入/撤销和推理退出等待。真实v5断网推理成功，详见开发进度检查点与OCR验证记录。原生断言、软件保护JSON快照和Qt销毁回调缺陷已修复；组合505项通过，退出/CI/隔离24项及12子测试通过。全仓与设置升级回归仍在检查，未发布。

后续设置升级390项通过；练习启动、课堂预设、文字层级285项及117子测试通过。修复练习模式不存在的可选文件读取与隔离问题，课堂私有文件加入发行包拒绝清单。全仓offscreen复跑中；没有执行真实鼠标/触摸注入。

## 2026-11-21 — 擦除性能与两项新页面反馈

橡皮输入的整页快照/序列化开销已离屏复现并改为删除内容增量撤销。6万远端线段热索引下，按下约510–700ms、松开2354–2581ms，修复后同场景各约2–3ms，整页复制3→0；不是实屏端到端延迟。补齐交错笔画/形状转换重做顺序，复制页面保留背景，背景数值序列化稳定。相关组合525项及28子测试通过。

用户新增反馈：预览页高频闪烁、删页提示名称错误。已用离屏Qt复现滚动条显隐引发的尺寸反馈循环，改为稳定预留滚动条宽度；3120组尺寸/页数探针收敛。删除提示改为持久页名和纯文本，确认按ID+文档代次定位。页面相关组合126项及7子测试通过；更新器与额外删除边界36项通过。

上一轮扩大回归2883项及1438子测试通过后2失败3错误，原因是执行期间编辑main.py使inspect读取磁盘新源码与进程旧行号不匹配。原更新器26项在固定代码下独立通过，不需改逻辑/断言。最终扩大回归已重新启动，期间冻结代码、只整理文档。可选OCR打包规则81项通过；未做实际冻结构建。持续遵守不使用子代理、不做实屏、不发布。

后续扩大回归因README/安全说明遗漏更新域名及自启注册表位置停止，已补齐文档。按JUnit续跑尚未成功记录的432项，发现并修复软件冲突卡片主题不同步、长翻译撑宽设置页、自定义自动保存输入框滚动定位早于布局完成；缩放测试替身适配屏幕参数。换行控件保留原文和原生点击语义，测试使用实际滚动布局。最后相关178项及13子测试通过（156.89秒）。

本地JUnit逐项审计：本轮限定范围共4378项，去重后4371项有通过记录、7项因离屏限制跳过，无未执行或未解决失败；设置升级390项另批通过，三个真实触摸/多点注入文件明确排除。记录跨多个源码检查点，不宣称单次最终源码全仓全绿。全部发现的失败已通过相关复跑；更新进度文档并仅提交明确的7个文档，代码、私有证据和密钥继续保留在本地，未推送或发布。

## 2026-11-21 — OCR弹窗层级与实际冻结验证

用户新增反馈“模型设置弹窗在画布下无法操作”已优先处理。根因是OCR窗口未加入画布原生归属/心跳队列，单独登记工具所有权不能保证层级。设置、进度、校正和目录选择器现于显示前登记到现有浮窗层级，关闭时注销；目录选择器排在设置之上并随父设置关闭。修复前3项层级用例失败；修复后OCR/生命周期/居中/教学层级/运行时隔离198项及12子测试通过（17.67秒）。未进行实屏操作。

随后继续剩余OCR冻结任务：隔离环境使用主程序、构建、可选OCR锁文件，pip check通过；以实际MyScreenDraw.spec构建主程序并使用新`--smoke-ocr`入口验证。最终EXE输出合成笔迹`123`，置信度0.99591，2.103秒；缺失模型返回invalid_bundle及退出码1，无伪造文本；网络审计均0次尝试。主程序--smoke-ui离屏启动也通过。20个可选依赖的49份原始许可/第三方声明逐文件校验通过；相关打包与入口隔离109项通过（5.16秒）。这些批次有覆盖重叠，不累加为新的全仓总数。

更新开发进度、OCR验证复现、第三方声明和计划，并独立提交文档。代码仍保留工作区，测试产物/模型/日志不提交；未使用子代理、未推送/发布/签名，版本仍6.3.0。剩余产品身份核实、真实中文手写语料评估和完整发布包验收继续保留未完成状态。

## 2026-11-21 — 未框选笔迹提示阻塞操作

用户截图反馈的提示仍来自OCR选区校验失败时的静态模态消息框，是上次窗口层级修复遗漏的路径。修复前新增2项离屏测试均记录到ApplicationModal且不在画布浮窗队列中；测试自行退出旧模态循环，不会挂死或操作桌面。

改为单个可复用、纯文本、非模态提示，首次显示前加入现有画布层级；确定、Esc、关闭均注销并释放。选区无效取消旧识别并清理上下文/插入位置/定时器；有效选区重试先收起提示，取消与退出也清理。可继续使用框选工具，后台隐藏或教学暂停时延迟回调不会重新显示提示。

宿主25项通过；最终OCR/生命周期/居中/教学层级/运行时隔离/对话框翻译组合157项、28子测试通过（18.71秒，包含宿主25项）。证据为`.git/codex-validation/ocr-selection-notice-before-20261121.xml`及`ocr-selection-notice-final-20261121.xml`。本轮没有改动测试期间的生产代码，没有实屏或子代理；未重建EXE，旧冻结产物不含本次修复。更新四份进度/验证/计划文档并独立提交，源码继续保留工作区，未推送或发布。

## 2026-11-21 — 当前启动解释器缺少OCR依赖

用户继续报告缺少运行依赖。只读进程核实为py.exe启动默认Python3.11，而已准备的OCR环境是另一隔离解释器；模型路径已正确保存。上次使用说明未使当前启动环境就绪。本轮先锁住既有55个发行包版本，补装12个缺失OCR包，原有版本0变化且pip check通过。

在实际默认解释器运行主程序--smoke-ocr，合成笔迹识别为123，置信度0.99591，1.313秒，网络尝试0；相关offscreen回归56项通过（4.38秒）。保留既有依赖的用户环境并不等于完整冻结锁环境；没有修改锁文件或生产代码。未读取用户笔迹或操作实屏，未结束正在运行的程序；保存并完全退出后按原方式重开即可使用补齐后的环境，模型目录不用改。私有证据为ocr-system-python-repair/smoke/regression-20261121对应文件，本次四份文档独立提交。

## 2026-11-21 — 大号中文手写检测尺度

用户“我是”截图说明合成数字验证不足。读取附件预览并离屏对照，同一v5 mobile在1.5/2倍图上读成部件，3/4/6倍无文字；直接整行识别可读出，定位大字检测尺度。生产流程增加最多三次缩小检测，仅无文字/低置信度/墨迹覆盖不足时触发，保留一个完整候选、多行结构和人工确认，检查当前请求取消，不更换模型或硬编码文字。

修复后7档同一样例缩放均为“我是”，加双行、单字、数字及空白共13场景符合预期，网络尝试0；这些是同一附件的变换，不能代表13个独立手写样本或总体准确率。原始画布数据未提供，不宣称已精确重放原图。新增13项流程回归在旧代码7失败6通过，最终组合141项通过（12.43秒）；已加入快速CI选择器。证据为本地ocr-scaling-real/before/regression-20261121文件，图片不提交。源码仍在工作区、四份文档独立提交；未重启用户程序、重建EXE、实屏、子代理或发布。

## 2026-11-21 — ClassIsland与教学软件核实弹窗补齐

用户要求继续其他未完成工作。审查发现密码验证/自检只有工具登记，ClassIsland设置密码、清除密码、档案选择和教学软件消息/确认/文件选择/核实进度也遗漏画布层级。白板和普通批注的9类入口修复前18项离屏回归均失败。

统一在显示前加入现有浮窗层级，完成后注销释放；ClassIsland独立设置组件使用宿主管理回调，两个文件选择入口改用非原生Qt实例。保留密码和终止确认的模态语义、默认否及纯文本，自检保持非模态；原有身份核实和代次失效检查不变，没有扩大产品名单或终止真实进程。

新增28项测试已加入快速CI：包括三次心跳排序、关闭释放、合成文件确认/取消、后台/教学暂停和真实密码计时器跨课前30秒/上课/不确定阶段放行。最终相关组合289项、28子测试通过（58.65秒），包含此前63项局部回归；证据为`.git/codex-validation/classroom-dialog-before/core/regression-20261121.xml`对应文件。代码保持稳定后再运行组合回归，没有在执行中编辑同批源码。

三份进度文档单独提交，源码仍保留工作区；未使用子代理、实屏、真实输入注入、重建EXE或发布。gh CLI仍不可调用，工单未同步。其他教学产品身份、独立真实手写语料和完整发行验收继续保留未完成状态。


## 2026-11-22 — 完整便携包与全仓诊断修正

延续上一检查点，修正DLL/教学资源spec的OCR收集隔离；实际PyInstaller构建发现OpenCV11个必要源文件被结构门禁拒绝，现仅按精确路径和原版SHA256允许，要求完整运行时并新增23项回归。取消用例采用工作线程事件约束，屏幕信号用例确认仅注销自身连接，产品取消和注销逻辑不变。

完整诊断4891项通过、12失败、11跳过、3770子测试通过，源码稳定；失败定位到两处测试边界并修正，最终相关范围224项及80子测试通过（8.05秒）。未再次全仓运行，完整诊断不能记为通过，各轮统计不累加。实际隔离验证包目录、重复ZIP、逐字节解压、离屏启动与EXE离线OCR通过，网络尝试0；本轮测试修正后193项构建输入与包摘要一致。

详见 [11月22日进度](docs/development-progress-2026-11-22.md)。源码/测试留在工作区，只提交文档。未使用子代理、实屏、真实输入、签名、推送或发布；独立中文手写语料、其他产品身份和远端CI仍待完成。
