# Project agent instructions

## Agent skills

### Issue tracker

需求、问题和规格使用 GitHub Issues。
读取、创建或更新工单前，先阅读 `docs/agents/issue-tracker.md`。

### Domain docs

采用 single-context 布局。
探索领域概念或提出架构变更前，先阅读 `docs/agents/domain.md`。



GitHub repository: https://github.com/wcr20140908/MyScreenDraw
GitCode repository: https://gitcode.com/wcr20140908/MyScreenDraw
GitHub 凭据：通过进程环境变量 `GITHUB_TOKEN` 提供，不写入仓库。
GitCode 凭据：通过进程环境变量 `GITCODE_TOKEN` 提供，不写入仓库。

若平台权限、匿名访问、下载或上传接口有真实阻碍，先完成可独立推进的工作并记录具体结果，不伪造发布成功，不将 token 放入程序或公开配置来绕过限制。

更新签名私钥（仅本地）：D:\MyScreenDraw\.git\keys\update-ed25519.pem
6.3.0 起，双平台发布同一 ZIP / SHA256 / Ed25519 描述文件；使用 sign_update.py 读取此私钥签名已经验收的包。保留私钥以便以后版本继续通过内置公钥验证。
