# CostPilot AI · S73–S75 开发备份

2026-12-28　本地开发及离线回归完成。独立验收请使用 CostPilot_S75_Muse.zip，操作单见 包内 docs/S73_S74_S75.md。release=false。未推送 GitHub。

## 直接试用

使用 Python 3.11+，在解压目录执行下列命令。打开 http://127.0.0.1:8775/ ，结束时按 Ctrl+C。两包均强制离线，运行成品不需要 Node。

```
python -I -S -B run.py test
python -I -S -B run.py serve 8775
```

## 改动范围

- S73　CP60、CP63 和 CP66 的原理图默认按宽度展示完整图框。适配、2×、4×、8× 可切换。点击位号、网络或关联引脚定位，保留工程坐标。名称、型号、料号、引脚名和焊盘中心可在图外阅读。
- S74　PCB 采用板框比例显示，补齐 CP60 的 55 个焊盘。两图共享当前位号、网络、引脚和倍率。设计检查会先核对原理图引脚的真实连线与 PCB 网络。界面按已核对的引脚号关联两图，导线按原始 LINE 所属 WIRE 的 NET 值着色。CP66 另有分层视图，通孔贯穿所有层。长度按中心线计算，不计过孔及铺铜。
- S75　「返回修改区」定位当前输入框，保留当前文字。预览与确认沿用原有校验。版本差异以当前页历史中相邻的两个工程为准，包含重开。修改层数、引脚用途或增益后可查位号、网络和走线差异。切换工程、撤销和重做都会重置联查选择。与上一版对照限于显示的项目，不能用作完整工程差异报告。

## 验证记录

- 离线核对 G2、G3、ADC、LED、2L、4L 六种方案 220 对引脚和焊盘。每份工程以 200 套重开后回读一致。React 测试逐项检查选择、切图、放大、复位以及版本差异，检查期间原工程数据未变。
- 本地浏览器核对四层板 LED_IO 从 U1.3 到 R3.2，V33 在内层 2 为 4 段、底层 0 段。CP63 从采样切换到状态灯，CP60 增益修改、撤销和重做。390 × 844 下初版 4× 的文字仍小，增加 8× 与独立引脚文字后再测双层板。直接点选 R3.2，桌面及窄屏均可查焊盘中心。窄屏适配时细小目标建议放大或通过列表选择。
- 本次验证工作台回读和已有模板修改。不支持任意拖动布线、任意工程编辑或实际覆铜显示。没有新增嘉立创原生 DRC、真实 DeepSeek 调用、实物或采购降本证据。此前的 S72 回传可用 close72.py 单独复核。examples 沿用 S72 样例，未包含 Muse 本轮回传。

## 开发与恢复

本地分支 develop/s73-75。增量要求已有 S72 收尾提交 a51afae8ad53e02c5a2c87029ebd3de1f7f68597。在包含该基线的仓库副本根目录放置 S75_delta.bundle，选择未占用的本地分支恢复。静态资源由源码构建，ZIP 已附成品。

```
git bundle verify S75_delta.bundle
git fetch ./S75_delta.bundle refs/heads/develop/s73-75:refs/heads/review/s75-dev
git rev-parse review/s75-dev
```

在独立开发副本使用 Node 24 和 frontend/package-lock.json 对应依赖，避免改写原始验收包。以下命令从副本根目录运行。重打包需在输出目录另放 S75_delta.bundle 和上一级的 S72 收尾包。

```
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
python -I -S -B scripts/stage9/accept75.py output
node scripts/stage9/ui75.cjs output/fixture75.json
python -I -S -B scripts/stage9/pack75.py ../CostPilot_S72_Closeout.zip output/CostPilot_S75_Muse.zip output/CostPilot_S75_Development.zip
```
