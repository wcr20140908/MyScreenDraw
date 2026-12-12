# 构建与发布

更新于 **2026-12-12**。源码、Windows 版本资源及 `build.ps1` 当前为 **6.5.0-beta.1**；`create_release.ps1` 仍保留正式版 **6.4.0** 门禁，不是当前开发版的发布入口。6.4.0 正式包已完成封存、Ed25519 更新签名、GitHub / GitCode 发布及匿名下载核对，见[正式发布记录](release-publication-6.4.0-2026-11-28.md)。[历史收尾记录](release-closeout-6.4.0-2026-11-28.md)中的 `ci_validation_only` 包仍作为早期候选保留。

本页说明维护者执行发布时的流程。6.4.0 实际发行保留已验收程序字节，重新生成正式清单和固定 ZIP，经两次启动、解压核对、发布专项测试后使用正式封存入口验收，再绑定提交签名发布。6.3.0 的已发布证据保存在[历史验收记录](release-validation-6.3.0.md)，不要移动旧标签或替换旧附件。

## 准备独立构建环境

使用 Windows x64、Python 3.11.9，并在虚拟环境安装锁定依赖：

```powershell
python -m pip install -r requirements.lock -r requirements-build.lock -r requirements-ci.lock
```

运行依赖、构建工具、测试工具分别由三个锁文件管理；OCR 组件另用 `requirements-ocr.lock`，不加入主程序包。固定依赖不等于跨机器生成相同 EXE；固定归档只证明对相同输入树采用规定压缩器可以复现 ZIP。

6.5.0 构建另需 .NET 8 SDK 或支持 `net8.0` 的更新 SDK，用于生成随应用提供的 ClassIsland 配套插件。`build.ps1` 调用 `scripts/bundle_classisland_plugin.py` 后才记录源码快照；脚本生成 `assets/classisland/ClassIsland.MyScreenDraw.cipx` 和 `bundle.json`。单独开发可运行 `python scripts/bundle_classisland_plugin.py --dotnet <dotnet.exe路径>`。应用使用者不需要安装 SDK。

`MyScreenDraw.spec` 校验插件包、生产源码摘要与描述文件一致，发布资源清单只允许这两个配套文件。插件生产源码改变后必须重新构建，不得只改摘要绕过校验。该本地插件包不是 6.5.0 应用候选包。

`build.ps1` 会在测试之前删除仓库的 `build/` 和 `dist/`。先保留需要的证据和产物，再在独立工作目录运行。脚本为 pytest 设置 Qt offscreen，但目前不会统一设置 dummy 键盘后端和禁止系统键盘，也只排除三个触控文件；`test_window_stacking.py` 等原生用例需按[测试指南](testing.md)审查。不能把该脚本命令直接当作绝不操作桌面的检查。

## 6.5.0 Beta 1 本地试用候选

这次候选用独立输出目录执行 PyInstaller，不清理仓库已有的 `build/` 和 `dist/`。把许可证放在 EXE 旁，使用 `scripts/ci_frozen_smoke.py` 的预览校验：可接受 `x.y.z-beta.N`，但归档必须标记 `ci_validation_only: true`。原 EXE 和解压 EXE 各做冻结启动检查；固定归档、解压一致性、SHA-256、资源与隐私边界仍校验。见 [本轮验证](beta1-validation-2026-12-12.md)。

下面记录正式流程的脚本步骤；`build.ps1` 当前仍锁定开发版本并调用只接受稳定版本的封存门禁，不要把它当作本地 Beta 校验方式，也不要放宽正式门禁来发布试用包。`create_release.ps1`、签名入口和已发布的 6.4.0 不变。

## 显式 Beta 发布入口

稳定版脚本仍只接受稳定版本，不通过放宽它的门禁来发布 Beta。`scripts/beta_release.py` 是单独的预发布入口：用已验证的本地候选封装非 CI 的 `prerelease` 清单，保留原 EXE 和资源，重做两次固定 ZIP、解压内容和两次离屏启动，再绑定干净提交、源码摘要及通过的测试报告生成 Beta 收据。

`sign_update.py --beta-directory <目录>` 只对这个收据绑定的 Beta 字节签名；客户端仍使用原有内置公钥验证。GitHub 先建草稿，上传三份附件并回下载核对后才公开，始终保持 `prerelease: true`，不变成最新稳定版。GitCode 的 `release_status: pre` 是公开预发布，不是私有草稿；Beta 不改成 `latest`。上传时保留签名 URL 返回的全部存储头，尤其 `Content-Type`，并核验匿名元数据与附件。缺少平台凭据或验证失败时记录阻碍，不把另一平台的成功当作双平台成功。已存在的不同附件或标签不能覆盖。

## build.ps1 的实际步骤

1. 校验当前开发版本为 6.5.0-beta.1，检查路径边界，清理 `build/`、`dist/`，构建配套插件后记录源码快照。
2. 执行 pytest，排除 `test_touch_injection.py`、`test_multitouch_injection.py`、`test_multitouch.py`。
3. 用 `MyScreenDraw.spec` 构建无控制台、禁用 UPX 的 onedir。分析时限制 DLL 来源，检查 Qt 平台、八语翻译、PDF/SVG、TLS 和软件 OpenGL 等必需依赖。
4. 检查许可证、精确教学资源、软件图标来源及包内容，拒绝用户数据、日志、截图、凭据、裸源码和 OCR 模型混入主包。
5. 由脚本包装器设置离屏与禁用系统键盘环境，运行原 EXE 的 `--smoke-ui`，检查退出码和 EXE 哈希；清理自检数据并再次检查包。
6. 写入 `RELEASE-MANIFEST.json`，记录版本、EXE 哈希和 `signature: none`；此项表示没有 Authenticode 签名。
7. 用 `portable_archive.py` 打包，检查 ZIP 路径、成员、大小、CRC、x64 PE、清单与哈希；解压并逐文件核对，再离屏启动解压 EXE。
8. 通过 `release_artifact.py seal` 绑定源码快照、ZIP、EXE 与检查结果；最后提升 ZIP、校验文件及收据，收据作为最后的提交标记。

此流程成功时的输出是 `dist/MyScreenDraw/`、根目录 `MyScreenDraw-v<当前版本>-windows-x64.zip`、同名 `.zip.sha256` 和 `build/release-receipts/` 下的正式验收收据。ZIP 根部直接包含 EXE、`_internal`、许可证及清单。收据不是数字签名，也不代表已经发布。本次 6.5.0 Beta 1 候选不走正式封存。

递归源码、教学资源和图标等打包输入必须与验收一致。源码或资源发生变化后旧收据失效；不要只改校验文件或改名来放行另一个包。正式发布还要求干净工作树、输入由指定提交跟踪，并核对远端提交和标签。

## 历史候选与正式流程的区别

11 月 28 日较早的候选使用独立的本地验证构建与 `scripts/ci_frozen_smoke.py` 路径，完成全量离屏回归及冻结检查；该轮没有执行正式封存、签名或发布步骤。它的文件名为 `MyScreenDraw-v6.4.0-windows-x64-closeout.zip`，摘要见[最终收尾](release-closeout-6.4.0-2026-11-28.md)。不能将其改名后宣称正式收据已具备。

最终 EXE 的整套实屏、目标设备、长期课堂与在线 CI 覆盖仍应按实际结果说明。此前实屏证据保留在[第一候选记录](release-validation-6.4.0.md)，不冒充最终 EXE 的新一轮全覆盖。

## 发布前核对

- 同步 `version.py`、`version_info.txt`、构建/发布门禁、release notes、CHANGELOG、README、安全说明及当前指南。
- 冻结明确提交，记录离屏结果、失败和跳过原因；最终包、源码、EXE、收据及校验文件一致。
- 对最终 EXE 验证项目保存恢复、教学进程与资源、更新失败回滚、旧版数据迁移；有授权时单独记录原生输入和物理设备测试。
- 检查 ZIP 不含个人数据、原始截图、日志、凭据、签名私钥或开发环境；检查许可证与实际资源对应。
- 明确 Windows、DPI、多屏、普通权限、断网、无 Python 环境和长期使用的已覆盖与未覆盖范围；不以离屏替代这些结果。
- 发布完成后再把候选状态和下载入口改为正式状态，不能提前编造 6.4.0 在线下载。

更新器专项应覆盖下载取消、未知总大小、错误签名/哈希、旧进程退出等待、文件占用、安装重启失败及回滚。源码目录拒绝应用内覆盖安装。手动迁移按[用户指南](user-guide.md)先备份、完全退出、换新目录；历史 6.0.0 更新器缺陷不能由新版本的更新器测试追溯修复。

## 授权发布后的双平台流程

以下命令需要已验收且绑定明确提交的正式包、收据和本地签名环境；6.4.0 已按此流程完成签名和双平台发布。将占位符换成实际值，凭据只通过进程环境提供，不写入命令记录、Git remote、程序或公开配置。

1. 同步两平台的发布提交；在对应干净源码上完成正式构建与验收。两平台版本标签均绑定同一验收提交，不覆盖已有不同目标。
2. 用本地 Ed25519 私钥签署已验收字节。工具会核对收据和客户端内置公钥，拒绝覆盖不同描述文件：

   ```powershell
   python -B sign_update.py sign --commit '<完整提交哈希>' --key '<本地私钥路径>'
   python -B sign_update.py verify --commit '<完整提交哈希>'
   ```

3. 在已配置 `GITHUB_TOKEN` / `GITCODE_TOKEN` 的维护者进程中执行双平台入口：

   ```powershell
   python -B publish_release.py --commit '<完整提交哈希>'
   ```

4. 脚本检查包、收据、描述和两平台提交，创建 GitHub draft / GitCode pre，上传同一 ZIP、`.sha256` 和 `MyScreenDraw-v6.4.0-update.json`，回下载核对后才转为公开。GitCode 自动生成的源码归档不能代替便携包。
5. 发布后匿名回下载核对；可用 `--verify-public` 单独复核。中断后的 `--resume` 只复用同标签、名称、说明和相同附件字节，不覆盖冲突附件。遇到权限、限流或平台失败，保留具体结果，不声称另一平台也已成功。

`create_release.ps1 -Commit <完整提交哈希>` 是 GitHub 单平台辅助入口，不完成 GitCode 发布，不能当作双平台流程。数字签名、清单与 Windows 提示的区别见[签名说明](code-signing.md)。

6.4.0 实际发布遇到 GitHub 草稿按标签查询 404、GitCode 成功上传响应不是 JSON，以及 GitHub 匿名元数据查询 403。此次使用维护端的兼容处理完成发布和独立核验；当前通用脚本尚未修正前两项，重用前应先处理草稿 ID 查询与对象存储响应，不能直接重复创建或覆盖附件。详情见[发布接口记录](release-publication-6.4.0-2026-11-28.md#发布接口处理记录)。

## 发布后的文档跟进

把实际下载、哈希、签名描述、匿名验证和未覆盖项写入当版验收记录。仅更新文档不改变历史 ZIP；文档跟进可推进主分支，但不得移动已发布标签或重签另一组字节来替换旧包。公开文档只记录脱敏结果，原始实屏和本地运行证据保留在私有目录。
