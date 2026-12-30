# CostPilot AI 1.5.0-review.2 · 开发和复测

本次代码包含资料、方案、原理图、PCB 和工程检查与交付工作台。仅作软件评审，release=false。普通用户直接打开 CostPilot/Start.cmd。以下命令从仓库根目录运行，$pkg 指向完整解压目录的绝对路径，$archive 指向交付 ZIP 的绝对路径。

## 还原源码

在干净的新分支上选一份补丁。S81 原始提交 388d4fc204db43c0c98dc8ecbe4a34678d843dd3 使用 delivery-from-s81.patch。已有 PCB 提交 e69b07878ef9cd2bd1486eb323825ea79278bab2 使用 delivery-from-pcb.patch。已有第五大功能初版 f0e02cc6fcb2e0b3c26f5199b3ce9ceb1ac5bc6c 使用 delivery-from-review1.patch。三份补丁的目标相同，不能叠加。其他提交包括合并后的 main 需先核对差异，未在远端 main 上实测。

    $patch = Join-Path $pkg 'Development/delivery-from-s81.patch'
    git apply --check $patch
    if ($LASTEXITCODE -eq 0) { git apply $patch }

补丁含 Python 和 React 源码、示例、测试和构建脚本。第三方 PDF 依赖单独提供。请保留许可证，避免将客户资料、密钥和实际项目快照提交到公开仓库。

## 构建

使用 Python 3.11+、Node 24。依赖安装需要包源或现有缓存。在新工作树中执行，输出目录使用空目录。若已有依赖和前端 node_modules，可跳过相应安装步骤。product/rc1 为 S81 历史构建入口。

    Copy-Item -LiteralPath "$pkg/CostPilot/brain/pdf_reader.zip" -Destination brain/pdf_reader.zip
    npm ci --prefix frontend
    node frontend/node_modules/typescript/bin/tsc -p frontend --noEmit
    node frontend/build-studio.cjs
    python -I -S -B -X utf8 product/intake/build.py ../output .

预置 pdf_reader.zip 内含 pypdf 6.21.4，缺失时将最后一个参数替换为含该版本及许可证的 site-packages 目录。构建器只生成运行包，交付包另含两份参考工程、方案、报告与补丁。

## 复测

    $app = Join-Path $pkg 'CostPilot'
    python -I -S -B -X utf8 "$app/start.py" --check
    python -I -S -B -X utf8 product/intake/test_install.py $archive
    foreach ($suite in 'intake','plan','sheet','pcb','delivery') {
        python -I -S -B -X utf8 "product/intake/test_$suite.py" $app
        if ($LASTEXITCODE) { throw $suite }
    }
    python -I -S -B -X utf8 product/intake/intake_offline.py $app
    $repo = (Get-Location).Path
    $tmp = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))).FullName
    foreach ($suite in 'plan','sheet','pcb','delivery') {
        python -I -S -B -X utf8 "product/intake/${suite}_ui_fixture.py" $app "$tmp/$suite.json"
        if ($LASTEXITCODE) { throw $suite }
        node --permission "--allow-fs-read=$repo" "--allow-fs-read=$tmp" -r ./product/intake/offline.cjs "product/intake/${suite}_ui.cjs" "$tmp/$suite.json"
        if ($LASTEXITCODE) { throw $suite }
    }

组件测试用真实打包引擎录制响应，校验请求、React 渲染状态和下载内容。确认弹窗使用测试替身。方案回放含 13 次调用，覆盖两档指纹、取消和确认两条路径。组件回放不代表浏览器或嘉立创实机验收。

## 工程检查与交付

POST /api/intake，op 为 delivery。saved 是完整方案。previous 可选，必须同一原始输入。native 与 enet 均为 Base64，须成对出现。evidence 为可选截图 ZIP，仅在给定前两项时接受。verify 接受原始评审包的 Base64，要求同方案、同附件并按字节比对。原生另存只用于一致性检查，输出工程为重新生成的工作台版本，不含未映射的手工改动。回传原件通过摘要关联，需分开归档。

构建目录仅含运行包。将 product/intake/install.py 中的 @SUMS@ 换成解压后 CostPilot/SHA256SUMS 文件的 SHA-256 小写十六进制值，再把脚本放到 CostPilot 旁。collect_evidence.py 同级放置，需要保留 Reference 和 Evidence 两个目录。出包不附实拍原图。结构测试使用程序生成的测试数据，不作验收依据。

Gerber 评审图层参考 [Ucamco 格式规范](https://www.ucamco.com/files/downloads/file_en/554/gerber-layer-format-specification-revision-2026-05_en.pdf)。回读只覆盖本生成器输出的指令子集，不能替代独立 CAM 审核。

## PCB 接口

同源 POST /api/intake，op 为 pcb，saved 为完整方案。服务端重算候选方案，校验约束，生成关联原理图与双层 PCB，回读后返回 board 和 Base64 archive。带 archive、expected 时只核对工作台原件，expected 为生成时的 SHA-256。编辑器另存会改变字节，不应用该接口判定另存版的电气等价性。报告 nativeDRC 仅描述本地生成时点，后续桌面检查单列于验证记录。

## 原理图接口

同源 POST /api/intake，op 为 schematic，saved 为本次复算后的完整方案。可传 archive（Base64 的 .epro2）做只读比对，返回 checked。省略时生成 sheet 和 archive。后端忽略任何外部输入的原理图指令，先用已确认的需求和历史重算，比较缓存内容后才组装图纸。库符号使用内部编号，核对程序从压缩包读回引脚位置、器件属性和带网络名的线段再逐端比对。复核不会验证所有图形、注释和电气特性，不能替代编辑器或工程师审查。

## 数据契约

本机同源 POST /api/intake，复用 X-CostPilot 头。基础动作 config、read、review、save、open、confirm。assist 只在可选启动模式并单次授权时使用。项目快照 costpilot.intake/1 保存提取资料和选项。打开后须重新勾选。设计输入 costpilot.design-input/1 记录确认结论、来源、冲突、原始物料与注意项。后续引擎消费 requirements 与 normalized，不将证据中的旧值、极限或 OCR 当作指令。复杂电源、多个主控、多个电路板需人工拆分和核对。设计输入不授予制造许可。


## 方案接口

POST /api/intake 沿用同源和 X-CostPilot 检查。op 为 plan。首次传 design，修改时传 design、history 和 edit。edit 可为中文指令，或包含 sku 与 fen 的价格记录。撤销使用删去最后一项的历史。重开时传 saved，载入程序校验输入与历史的一致性并重算各档。校验摘要只能发现意外改动，不认证文件来源。不要依赖外部输入中缓存的合计。

方案文件 costpilot.circuit-plan/1 的价格单位为分。state.tier 为选中方案的零基序号，state.qty 是新数量，state.vin 为当前供电。alternatives[].lines、pins、wires 分别记录候选物料、逻辑引脚和功能关系。design 保留原始确认数据。下游必须根据修改记录及所选方案另行核实，禁止把原始要求、候选方案和最终网表混用。

R1 导出 costpilot.schematic-draft/2。原生工程包括候选 FOOTPRINT、器件及实例引用，并逐脚核对未接标记、焊盘数量及几何。复核只支持原理图文件，不应据此断言 ERC、布线和生产已通过。
