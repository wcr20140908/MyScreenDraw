# 开发状态快照

快照日期：**2026-11-14**。

本页用于区分已发布 v6.3.0、当前工作树实现、已运行验证和计划中的门禁。它不是发行说明，也不表示当前 WIP 已可供用户下载。

## 已发布基线

- `version.py` 当前仍为 `6.3.0`。
- v6.3.0 于 2026-10-29 在 GitHub 与 GitCode 正式发布。
- 两平台发布同一 Windows x64 ZIP、SHA-256 校验文件和 Ed25519 签名更新描述文件。
- 发布包绑定提交 `d12e1e03a379d574c64c1ddfb5fd9a8310ba0ec1`。
- 发布验收是离屏与冻结包范围，不包含物理教学触屏、Windows 11 全覆盖、多屏混合 DPI、实际听感或长期课堂使用。

完整证据见 [6.3.0 构建与离屏验收记录](release-validation-6.3.0.md)。

## 当前 WIP：#21

[#21](https://github.com/wcr20140908/MyScreenDraw/issues/21) 跟踪以下未发布工作：

| 领域 | 当前源码方向 | 发布状态 |
| --- | --- | --- |
| F07 保存健康 | 配置、名单、自动保存和课堂档案按组件记录失败/恢复；非模态提示；退出时自动保存失败给出备份建议 | 未发布 |
| F08 诊断隐私 | 默认诊断不记录姓名、文件名、路径或任意异常文本；只清理自有诊断；保留策略和脱敏支持导出 | 未发布 |
| N03 课堂配置档案 | 最多三个本地命名档案；只保存课堂偏好；切换前预览、可撤销、有限 JSON 导入导出 | 未发布 |
| F12 Qt 打包门禁 | 精确保留八个 Qt 翻译，审计 DLL/插件/翻译来源，保留 QtNetwork、PDF/SVG、软件 OpenGL 和 offscreen | 未发布 |

课堂配置档案不会替换当前文档，也不应包含名单、路径、更新设置、日志或教学进度。诊断隐私修复不会追溯删除 v6.3.0 已写入旧日志的个人信息。

Qt 便携包收窄同时延续 [#20](https://github.com/wcr20140908/MyScreenDraw/issues/20)。#20 的目标是排除构建机外部 DLL、把 Qt 翻译收窄为八种支持语言，并在不削弱 HTTPS、Ed25519、PDF/SVG、Qt IPC、软件 OpenGL 和 offscreen 的前提下减少包体积。

## 调研状态

- 快捷键与无障碍：已有现状/方案调研；完整键盘导航、快捷键发现、冲突处理和无障碍门禁**尚未实现、测试或发布**。
- ClassIsland 课前、锁定和防拖堂协作：调研进行中，未实现。
- 与指定批注软件进程的冲突机制：调研进行中，未实现。
- 手写转文字：调研进行中，未实现。

后三项为刚授权的只读研究，尚无完成报告，因此本页不假造报告路径、实现方案或验收结果。已发布的明确全局快捷键仍是 F12，语义为隐藏到系统托盘，不是退出。代码中的 accessible name、Qt 默认 Tab 行为或调研建议不能作为完整无障碍实现的证据。

## 当前验证事实

- 独立 PyInstaller 构建已成功。
- 对冻结程序执行 `--smoke-ui` 已成功。
- CI 同款冻结验证已在本地成功完成：两次固定 ZIP 字节一致，ZIP 验收通过，解压内容核对通过，原冻结 EXE 和解压后 EXE 的 `--smoke-ui` 均通过。
- 该未签名 ZIP 为 **42,657,631 bytes**，SHA-256 为 `d9f963ed78f554879d000657040e59d7bb501c129bedb7a4b73ad65b9d3fe105`；`validation.json` 标记 `deterministic_zip=true`、`frozen_startup=true`、`extracted_startup=true`、`ci_validation_only=true`。
- 这只证明当前本地 CI 冻结验证路径，不是正式发布、发行收据或完整业务验收。
- 一次完整仓库测试因没有正确设置 `PYNPUT_BACKEND=dummy` 出现 82 个 setup error；这是测试环境初始化问题，不是 82 个产品断言失败。
- 修正为 dummy backend 的全仓回归正在后台重跑；本快照约完成 40%，尚未形成最终有效结果。
- 因此当前工作树不能描述为“全量通过”“发行冻结包已完成完整业务验收”或“可发布”。

在最终结论前至少需要：

1. 使用 `QT_QPA_PLATFORM=offscreen` 和 `PYNPUT_BACKEND=dummy` 重跑完整离屏套件；
2. 重跑 #21/#20 针对性回归；
3. 核对 PyInstaller 包内容、八个 Qt 翻译、二进制来源和压缩结果；
4. 对最终同一字节的冻结包重新运行 `--smoke-ui` 与必要业务验收；
5. 记录失败、跳过和未覆盖项，不用历史 6.3.0 结果替代当前结果。

## CI 工作流

当前工作树已生成 `.github/workflows/windows-ci.yml`、`requirements-ci.lock` 和 `scripts/ci_frozen_smoke.py`，但尚未得到线上结果。分层为：

- **quick**：每次 push 和 pull request；
- **full**：默认分支 push，或手动触发且 `full=true`；
- **frozen**：full 成功后执行；手动 `full=true` 也先运行 quick/full。

CI 权限为 `contents: read`，只做验证，不读取 secrets，不发布 Release，不上传签名描述文件，不使用发布令牌或本地签名私钥。quick/full 只上传测试 XML；frozen 只上传 `unsigned-validation.zip` 与带 `ci_validation_only` 标记的 `validation.json`，产物保留 7 天。工作流文件提交后仍需在 GitHub Actions 对对应提交实际执行，才能声称在线通过。

## 发布边界

当前 WIP：

- 不发布新版本；
- 不移动或重建 `v6.3.0` 标签；
- 不修改已发布 6.3.0 ZIP、checksum 或签名描述文件；
- 不使用发布凭据或签名私钥；
- 不把源码存在、测试存在、本地构建成功或 CI 文件存在写成用户功能已发布。

未来发布必须重新绑定明确提交、源码快照、ZIP/EXE 哈希、冻结验收、签名描述文件和双平台附件。详见 [测试与验收](testing.md)及 [发布指南](releasing.md)。
