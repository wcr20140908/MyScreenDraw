# ClassIsland 原生 SDK 验证

这里有两层测试，必须与“插件已在真实 ClassIsland 进程里执行”分开记录。

1. 使用 ClassIsland 2.1.0.1 SDK 和 Avalonia 的离屏窗口，逐项打开 106 种行动参数编辑器、160 项状态的规则和触发器编辑器；检查原生注册、行动执行生命周期、规则比较和触发器卸载。网络响应由测试控制。
2. 使用同一 SDK 的 `ActionBase`，连接隔离运行的真实 MyScreenDraw Qt 控件和本机 HTTP 服务。此时参数、通信和控件操作都是真实路径，但执行行动的进程仍是测试工具，而不是 ClassIsland。

编辑体验测试使用 Avalonia Headless、Skia 与 Fluent 控件主题生成离屏图片；不会捕获桌面。检查分类/搜索不会改变原配置、无结果搜索、显式真假选择、分秒输入、旧条件、常用情景、窄窗口和取消连接时保留原配对。图片仅代表插件控件的离屏预览，ClassIsland 实际主题可能不同。

## 运行

先在仓库根目录生成场景，再运行 SDK 验证。`<结果目录>` 应是测试专用目录。

```powershell
python plugins/ClassIsland.MyScreenDraw/Tests/NativeSdk/write_scenarios.py <结果目录>
dotnet run --project plugins/ClassIsland.MyScreenDraw/Tests/NativeSdk/NativeSdkTests.csproj -c Release -- <结果目录>
```

Python 的 `tests/test_automation_plugin.py` 自动启动隔离的离屏 Qt 运行环境并执行真实桥接测试。先构建此项目和 `Tests/ContractTests.csproj`，再将 `MYSCREENDRAW_DOTNET` 设置为 .NET SDK 可执行文件路径。配对信息经标准输入送入测试进程，临时文件由 Windows 当前用户加密，结束后清理，不写入报告。

`MYSCREENDRAW_AUTOMATION_REPORT_DIR` 可选，设置后保存逐步结果 JSON。报告明确写明 `runs_inside_classisland_process: false`。

## 给实际 ClassIsland 的测试资料

SDK 测试生成以下原生配置文件，不会安装插件、启动 ClassIsland 或自动修改它的配置：

- `ClassIsland-MyScreenDraw-106-disabled-workflows.json`：106 个工作流，全部禁用且没有触发器，便于检查每种行动的编辑器。
- `ClassIsland-MyScreenDraw-106-uri-workflows.json`：相同的 106 种行动，使用默认参数，只响应指定 URI 后缀 `myscreendraw-650-test/<行动标识>`。
- `ClassIsland-MyScreenDraw-ordered-uri-workflows.json`：按 `all-actions-isolated-scenario.json` 的顺序生成 114 个独立工作流，后缀为 `myscreendraw-650-test/step/001` 至 `114`。重复动作不会共用触发器。只有先生成场景文件才生成这一份。

上述 URI 工作流不会使用启动、时间或课程触发器。ClassIsland 原生处理器的路径为 `api/automation/run`，后面接对应后缀。实际操作必须遵守当前桌面测试工具的约束；本工具只生成数据，不调用这些 URI。

对应 SDK 的官方 `AutomationService` 从 `CommonDirectories.AppConfigPath/Automations/<CurrentAutomationConfig>.json` 读取配置。应在测试专用 ClassIsland 配置中载入这些文件，不覆盖个人工作流。载入后仍需在真实进程中确认插件、配对、自动化开关和每步结果。

114 步场景要求新建的测试 MyScreenDraw：普通白板和双人白板各从一页开始、无已有档案、无 PPT 放映。它会改变测试画布和设置。普通空历史的撤销/重做、缺失档案、未连接 PPT、缺少支撑的方块是**预期拒绝**，不算相应功能成功执行；PPT 正常放映、已安装识别组件的启用必须另测。已有笔迹的普通/双侧撤销重做，以及档案应用/恢复，由另一个真实 SDK 到 Qt 的 9 步测试验证，并检查三侧笔迹保留。

## 已有配对的单独执行工具

```powershell
dotnet <NativeSdkTests.dll> --execute <测试插件配对目录> <场景.json> <结果.json>
```

此模式只读取已有加密配对，不改配对；每步都执行原生 `ActionBase`，并检查场景中声明的状态或拒绝原因。它仍然运行在测试进程中，不能替代真实 ClassIsland 工作流验收。`--execute-stdin` 供隔离 Python 测试使用，从标准输入接收临时配对信息，避免密钥出现在命令行中。

需要把隔离 MyScreenDraw 的已启用配对交给测试 ClassIsland 时，可使用 `pair_runtime.py --app-data <测试数据目录> --plugin-config <测试ClassIsland配置目录>/Plugins/myscreendraw.automation --dotnet <dotnet路径>`。此工具只读取 `automation-private.json`，通过标准输入交给 SDK 工具保存为当前用户的 `pairing.dpapi`，不输出密钥、不启停应用、不修改自动化开关。ClassIsland 下次启动会载入；此流程验证加密配对恢复，不能记为设置页粘贴流程的测试。
