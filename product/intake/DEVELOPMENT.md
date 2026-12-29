# 资料与电路方案工作台 · 开发与复测

预览版 1.2.0-plan.2。适用基线为 costpilot-ai 的 388d4fc，亦可在包含该内容的合并提交 1b9d00f 上应用。S81 原包与新预览各自校验。若基线为 c050771，请只应用 Development/planner-R1-only.patch。三个基线补丁按所在提交选择一个。当前源码分支请使用 product/intake/build.py，原 product/rc1 构建清单仅适用于原 S81 提交。

## 使用同包内源码

正常体验只需解压后打开 CostPilot/Start.cmd。Development 供复测与恢复源码使用。若仓库尚未包含本功能，请在干净的基线新分支中执行以下命令，路径换成解压后的实际位置。已应用源码的工作区跳过这两行。

    git apply --check <解压位置>/Development/circuit-planner.patch
    git apply <解压位置>/Development/circuit-planner.patch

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

Development/circuit-planner.patch 为 S81 起点的累计补丁，包含第一大功能。若已应用 661c5c7 版本，请仅应用 Development/planner-from-R1.patch。每个基线只应用对应的一份补丁。不要直接覆盖有未提交改动的工作区。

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
