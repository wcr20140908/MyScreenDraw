# 笔锋质量与实时书写调研

2026-12-02；依据当前工作树、Qt 6.11.0、三款参考软件的固定版本源码及离屏输入。已只读核对本机三款主程序的版本与哈希，均与此前记录一致；未启动软件或读取用户板书。以下评价来自实现分析，不冒充实际手感体验。

**两类问题都能明显改善。优先修输入计时、连续边缘和抬笔变形，再调整笔锋风格。** 当前实现能证明几个直接原因，但不能据此判断用户设备上的延迟有多少毫秒。

## 为什么按速度变粗细会难看

目前“平滑”主要是在相邻输入点之间补直线，没有真正平滑轨迹。普通笔把宽度取整，每段单独画圆头线。默认 4 像素、没有压感变化时，速度笔锋只有约 2、3、4 三档；一档就是明显的台阶，补更多小段也不能消除宽度跳变。

速度计算使用“程序处理消息的时间”，没有使用事件自身的时间。界面暂停后集中处理消息，可能被误读为手突然加速。离屏探针保持坐标相同，仅把处理间隔从 20ms 改为 2ms，末宽就从 4 变成 2 像素。速度平滑按事件次数、宽度缓变按小段次数计算，采样密度也参与决定外观。

输入还有缺口：普通画布没有专门处理数位笔事件，双人白板却已有保留压感的转接。Qt 明确提示，退回合成鼠标事件可能压缩采样。[3] 应先统一输入路径、使用事件时间、保留小数宽度，再调笔锋。有真实压感时优先使用它；目前普通笔关闭速度会同时关闭压感，毛笔反而没有检查速度开关。

## 毛笔、书法笔为什么像“后来才补效果”

**毛笔确实在抬笔时重改已经显示的尾巴。** 移动时已使用毛笔宽度，抬笔后再回溯压细。本轮一条 60 段笔画，最后 16 段被修改，末宽从 20.4 变为 2.45 像素，足以造成“写完突然变尖”。毛笔还放大速度对粗细的影响，快慢交替更容易生硬。

书法笔从移动开始就在画扁笔尖，没有查到先画普通笔、再后台叠笔形的流程，离屏抬笔前后也完全一致。但它由许多独立填色、描边的小四边形拼成；同一直线只改变输入分段，边缘像素就会变化。因此接缝问题有证据，“异步叠加造成延迟”尚未证实。

## 三款常用参考软件，哪些值得学

**Ink Canvas Artistry 4.9.4：保留真实压感，模拟效果应谨慎。** 它使用 WPF 墨迹；检测到真实压感变化会跳过模拟。无压感笔锋却在收笔事件中重写点的压力、重新收尖，所以不能拿它证明“抬笔后美化也没有割裂”。值得学的是区分真实压感和模拟效果，而非照搬末尾重写。[5]

**InkCanvasForClass CE 1.7.18.10：最值得参考其“实时笔锋”路线。** 每根笔分别保存状态，对位置、压力分别做 1€ 滤波，混合真实压感与速度，只增量画新增部分，并标记已处理的笔画，避免再次套笔锋。这些设计与当前问题直接相关。但它的预览仍用短线近似，计时仍取处理时钟；“高级平滑”也可能在收笔后异步替换原笔画。应借鉴实时处理和状态隔离，不能把整套实现当成无跳变成品。[6]

**智绘教 Inkeys 20260502a：值得学活动笔与旧画面的分层。** 每笔有临时画布，加入统一刷新队列，再并入旧画面；荧光笔整层控制透明度。可是这个版本移动时画固定宽度直线，抬笔后才清除本笔图层并改画曲线。它提供了稳定朴素的书写路线，但这套“最后再平滑”不适合用来解决本次割裂感。[7]

## 推荐怎么做

**首选：在现有 Qt 中实现轻度去抖、均匀补点和连续轮廓。** 位置与粗细分别平滑，速度只作温和辅助；借鉴 Perfect Freehand 的左右边缘和转角处理，移植核心计算而非引入网页运行层。它的默认模拟压感依赖点间距离，仍需配合事件时间和统一采样，不能原样替换就算完成。[1] 1€ 滤波慢写更稳、快写更跟手，但参数过强仍会拖尾。[2]

移动、抬笔与导出共用笔形计算，已稳定部分保持不动，只更新笔尖附近很短的一段。真实减压形成自然收锋；触摸、鼠标没有压感时，采用克制的模拟收锋，可以平顺好看，但无法还原未输入的提按和笔毛姿态。重绘按显示节奏合并，期间的样本保留。

**复杂毛笔留到第二阶段。** libmypaint 已实现按实际笔宽安排落墨密度、单独平滑速度和补偿叠色，可用于墨色、干湿纹理；但接入原生库、图块和撤销会增加成本，不能替代前面的修复。[4] 三款参考软件根许可证均为 GPLv3，WPF 两款的整套界面也不能直接塞进 PyQt；优先移植设计。Perfect Freehand 为 MIT、libmypaint 核心库为 ISC，采用代码时保留各自许可与署名。当前项目本身使用 GPL-3.0-or-later。

当前已有局部重绘和空间索引，收锋缓存也只刷新本笔，10 月“全页缓存失效”的旧结论已过时。先测各阶段耗时，再决定是否分块缓存或后台计算。验收应比较同一轨迹在不同采样率、消息积压下的外观，以及抬笔前后的跳变，并兼顾旧笔迹存取、撤销和导出。物理跟手程度需以后实测，本轮不承诺性能数字。

必要源码：`main.py:7071`（计时与分段）、`7202`（笔形与收锋）、`7315`（绘制）、`6066`（提交）；`dual_whiteboard.py:587`（数位笔）。离屏脚本、前后图和参考源码保存在 `.git/codex-validation/pen-research-20261202/`。无可用 `gh`，未同步工单；web.run 多次为空，GitHub 匿名 API 限流，改用第一方网页、固定版本源码与存档下载核对。源码匹配版本不等于已证明本地二进制可重现构建一致。

参考资料：

1. [Perfect Freehand：轮廓实现](https://github.com/steveruizok/perfect-freehand/tree/main/packages/perfect-freehand/src)及[MIT 许可](https://github.com/steveruizok/perfect-freehand/blob/main/LICENSE)。
2. [1€ Filter 作者页面](https://gery.casiez.net/1euro/)，说明抖动与跟手延迟之间的取舍。
3. [Qt 6.11.0 数位笔事件说明](https://github.com/qt/qtbase/blob/v6.11.0/src/gui/kernel/qevent.cpp#L2533)及[官方绘画示例](https://github.com/qt/qtbase/blob/v6.11.0/examples/widgets/widgets/tablet/tabletcanvas.cpp)。
4. [libmypaint 画笔实现](https://github.com/mypaint/libmypaint/blob/master/mypaint-brush.c)及[ISC 许可](https://github.com/mypaint/libmypaint/blob/master/COPYING)。
5. [Artistry：收笔后模拟压力](https://github.com/InkCanvas/Ink-Canvas-Artistry/blob/18246e05f2cd24414059751ef76d923c2a45b2ca/Ink%20Canvas/MainWindow_cs/MW_SimulatePressure%26InkToShape.cs#L335)。
6. [CE：实时输入与滤波](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_TouchEvents.cs#L102)、[增量预览](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/Helpers/MultiTouchInput.cs#L122)、[收笔后处理](https://github.com/InkCanvasForClass/community/blob/8383002b5cc263e5bdf9104b3b559005d3a8b1c4/Ink%20Canvas/MainWindow_cs/MW_SimulatePressure%26InkToShape.cs#L1007)。
7. [Inkeys：活动笔画与收笔平滑](https://github.com/Alan-CRL/Inkeys/blob/b214cc06d3a113bc6bd5037e6cbd2dac0945a3d0/%E6%99%BA%E7%BB%98%E6%95%99/IdtDrawpad.cpp#L577)。三款 GPLv3 许可证均已按同一固定 commit 读取仓库根 `LICENSE`。
