# 6.5.0 Beta 1 发布记录（2026-12-12）

## 发布结果

**GitHub 和 GitCode 均已公开预发布，三份附件字节一致。** 本次包含手掌擦和双人白板两节教程；Release 正文使用维护者最后修改的发布说明。正式版仍为 6.4.0，旧标签、附件未变。

- [GitHub Beta 1 发布页](https://github.com/wcr20140908/MyScreenDraw/releases/tag/v6.5.0-beta.1)：`draft: false`、`prerelease: true`，发布于 2026-12-12 05:04:07 UTC。
- 发布提交：`ac9b0eb288f778b87aeb662cb9e50b2a47c8dfbb`，标签 `v6.5.0-beta.1`。随后文档提交不移动该标签。
- ZIP、SHA-256 和 Ed25519 更新描述文件均已匿名回下载，与本地字节一致。
- 实际调用应用的公开更新查询：两平台的**预览版均返回 `v6.5.0-beta.1`，稳定版均返回 `v6.4.0`**，四次查询无错误；两平台的预览签名描述绑定同一个发布提交。
- [GitCode 发布列表](https://gitcode.com/wcr20140908/MyScreenDraw/releases)：Beta 1 元数据为 `release_status: pre`、`prerelease: true`，创建于 2026-12-12 14:12:34 +08:00。该状态是公开预发布，不是私有草稿；没有改成 `latest`。
- 最初 GitCode 缺少环境凭据，曾暂缓发布。维护者提供本地凭据后，通过隔离的干净发布副本完成源码／标签同步和上传；未修改或上传本地凭据文件。

## 附件

| 附件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| MyScreenDraw-v6.5.0-beta.1-windows-x64.zip | 44486495 | `9ef75cc37165073f22d7f652571ae4a704ce134eb8685235dad0ffe14b9c0e1d` |
| MyScreenDraw-v6.5.0-beta.1-windows-x64.zip.sha256 | 110 | `dd945953c8c1e85dc6638b2dcfeb961091751a7b30eb4547aa1ecd89462778c3` |
| MyScreenDraw-v6.5.0-beta.1-update.json | 518 | `a765cd34d9688ba5c381ee9c8a64c6cc0100ff27bfbc89c679c6439e38c66315` |

EXE SHA-256：`3ee905b54b374af5dfbbb4a5fd3c0088ff868ecfd515efc3ce90effaee71c7c2`。源码与资源摘要：`9a4ee7d932a8a3cd97a96898bed819ab76b1a60bd9fdb082f6ebb886108d6d2b`（271 个输入）。

## 本轮校验

- 发布门禁、更新来源、文档与签名专项 **142 项测试、484 项子测试通过**；教程与发布集成 **65 项通过**。没有把历史结果当成重跑的全仓测试。
- 全新 PyInstaller 构建通过。发布封装保留候选 EXE 和全部资源，只改发行清单，标记 `prerelease: true`、`ci_validation_only: false`。192 个文件成员、两次固定归档、完整解压一致性、构建和解压程序的离屏启动通过。
- `sign_update.py` 使用原有本地 Ed25519 私钥签名；描述文件通过客户端内置公钥验证，并绑定提交、ZIP 大小、ZIP 和 EXE 哈希。私钥未复制或上传。EXE 本身没有 Authenticode 签名。
- 最终 EXE 两节教学的进入、素材加载和正常退出均通过离屏验证，退出码 0，私有目录已回收，普通数据路径未变。教程完整通关另由本轮源码离屏用例验证；不冒称成品完整通关或实体触屏验收。
- 发布前 Git 切换分支引起 48 个已提交文件 LF → CRLF，源码／插件摘要校验正确拒绝。逐文件确认仅换行不同且与 Git blob 相同后，恢复为已验收的原始 LF 字节并刷新 Git 文件状态；未放宽哈希或脏工作树门禁，保留中断输出。发布后的 `.gitattributes` 文档跟进固定插件源码的 LF 检出，不改变发布程序或移动标签。

- GitCode 上传首次失败，因为发布工具覆盖了对象存储签名指定的 `Content-Type`。保留签名返回的类型后上传和匿名回下载均通过；没有重新创建 Release、替换附件或跳过校验。工具同时修正 GitCode `pre` 的公开预发布语义，并为三份附件、保持预发布、非 JSON 上传回复补上测试。GitCode 兼容性、签名来源和文档关联回归 **108 项测试、401 项子测试通过**，与前面轮次有重合，不相加。

## 本地证据与限制

本地发布包保存在 `artifacts/MyScreenDraw-6.5.0-beta.1-release-ac9b0eb/`。构建、通过与失败的报告、冻结教程进出、签名验证及匿名回下载输出位于 `.git/code-validation/beta1-20261211/`；其中 `github-public-result.json` 记录 GitHub 公开状态，`gitcode-public-result.json` 记录 GitCode 匿名核验和双平台四次更新查询。该私有证据目录不随 Git 提交。GitCode 接口状态依据[官方 Release 创建文档](https://docs.gitcode.com/docs/apis/post-api-v-5-repos-owner-repo-releases/)。

物理手掌误擦率、真实触摸键盘与输入法、多屏混合 DPI、长期课堂使用仍待设备验证。本轮不操作真实桌面，旧候选的实屏覆盖见 [历史记录](beta1-validation-2026-12-12.md)，不当作对当前发布字节的实屏复验。
