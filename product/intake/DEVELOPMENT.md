# 资料与电路方案工作台 · 开发与复测

预览版 1.3.0-sch.2。S81 基线 388d4fc 用 Development/schematic-from-s81.patch，方案 R1 基线 267888e 用 Development/schematic-from-planner-r1.patch。已使用原理图首版 87a79b2 时选 Development/schematic-R1-only.patch。三选一，在干净分支执行。其他基线先检查差异。当前源码分支使用 product/intake/build.py 构建，原 product/rc1 构建清单仅适用于原 S81 提交。

## 使用同包内源码

正常体验只需解压后打开 CostPilot/Start.cmd。Development 供复测与恢复源码使用。若仓库尚未包含本功能，请在干净的基线新分支中执行以下命令，路径换成解压后的实际位置。已应用源码的工作区跳过这两行。

    git apply --check <解压位置>/Development/schematic-from-s81.patch
    git apply <解压位置>/Development/schematic-from-s81.patch

补丁包含 Python 与 React 源码、测试资料与两份演示设计输入、构建脚本和测试。第三方 pypdf 6.21.4 未写入补丁，可从解压包的 CostPilot/brain/pdf_reader.zip 拷贝到仓库 brain/pdf_reader.zip，或在构建时传入含该版本及许可证的 site-packages 目录。不要将客户资料、密钥或项目快照提交至公开仓库。

## 对解压包复测

第一项运行自检，第二项测试安装清单和损坏副本，第三项做数据与接口测试。以下均在仓库根目录执行。路径含空格请加引号。

    python -I -B -S -X utf8 <解压位置>/CostPilot/start.py --check
    python -I -B -S -X utf8 product/intake/test_install.py <原ZIP路径>
    python -I -B -S -X utf8 product/intake/test_intake.py <解压位置>/CostPilot
    python -I -B -S -X utf8 product/intake/test_plan.py <解压位置>/CostPilot

安装 frontend 锁文件依赖后，可执行组件测试。该测试模拟 React 状态和下载，实际调用解压包的 Python 接口，不启动浏览器，模型调用使用测试替身。

    node product/intake/ui.cjs <解压位置>/CostPilot

方案组件采用已打包的 Python 引擎录制 9 次调用，再用 React 组件逐次比对请求并回放响应。测试数据路径使用临时目录。

    python -I -B -S -X utf8 product/intake/plan_ui_fixture.py <解压位置>/CostPilot <临时目录>/cases.json
    node product/intake/plan_ui.cjs <临时目录>/cases.json

    python -I -B -S -X utf8 product/intake/test_sheet.py <解压位置>/CostPilot
    python -I -B -S -X utf8 product/intake/sheet_ui_fixture.py <解压位置>/CostPilot <临时目录>/sheet.json
    node product/intake/sheet_ui.cjs <临时目录>/sheet.json

## 原理图接口

同源 POST /api/intake，op 为 schematic，saved 为本次复算后的完整方案。可传 archive（Base64 的 .epro2）做只读比对，返回 checked。省略时生成 sheet 和 archive。后端忽略任何外部输入的原理图指令，先用已确认的需求和历史重算，比较缓存内容后才组装图纸。库符号使用内部编号，核对程序从压缩包读回引脚位置、器件属性和带网络名的线段再逐端比对。复核不会验证所有图形、注释和电气特性，不能替代编辑器或工程师审查。

## 从源码重建

在仓库根目录使用 Python 3.11+ 与项目已有的 Node 环境。确保 PATH 可找到 python。输出目录中不要已有同名 ZIP。第一行仅在未装前端依赖时需要。

    npm ci --prefix frontend
    node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
    node frontend/build-studio.cjs
    node product/rc1/ui81.cjs
    python -I -B -S -X utf8 product/intake/build.py <空输出目录> <site-packages路径>

重建脚本生成包含 CostPilot 运行目录的 Windows 包。交付时另附的 Development 及验收记录不参与应用启动。压缩字节可能随环境不同。请校验 SHA256SUMS，并运行自检。

## 数据契约

本机同源 POST /api/intake，复用 X-CostPilot 头。基础动作 config、read、review、save、open、confirm。assist 只在可选启动模式并单次授权时使用。项目快照 costpilot.intake/1 保存提取资料和选项。打开后须重新勾选。设计输入 costpilot.design-input/1 记录确认结论、来源、冲突、原始物料与注意项。后续引擎消费 requirements 与 normalized，不将证据中的旧值、极限或 OCR 当作指令。复杂电源、多个主控、多个电路板需人工拆分和核对。设计输入不授予制造许可。


## 方案接口

POST /api/intake 沿用同源和 X-CostPilot 检查。op 为 plan。首次传 design，修改时传 design、history 和 edit。edit 可为中文指令，或包含 sku 与 fen 的价格记录。撤销使用删去最后一项的历史。重开时传 saved，载入程序校验输入与历史的一致性并重算各档。校验摘要只能发现意外改动，不认证文件来源。不要依赖外部输入中缓存的合计。

方案文件 costpilot.circuit-plan/1 的价格单位为分。state.tier 为选中方案的零基序号，state.qty 是新数量，state.vin 为当前供电。alternatives[].lines、pins、wires 分别记录候选物料、逻辑引脚和功能关系。design 保留原始确认数据。下游必须根据修改记录及所选方案另行核实，禁止把原始要求、候选方案和最终网表混用。

R1 导出 costpilot.schematic-draft/2。原生工程包括候选 FOOTPRINT、器件及实例引用，并逐脚核对未接标记、焊盘数量及几何。复核只支持原理图文件，不应据此断言 ERC、布线和生产已通过。
