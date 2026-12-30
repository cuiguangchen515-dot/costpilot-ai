# CostPilot AI 1.6.0-preview.4+rfq.1 · 开发与验收

源码补丁任选一份，不能叠加。在新分支使用 git apply --check 通过后再 git apply。已有其他改动时请先比对。

| 基线 | 补丁 |
| --- | --- |
| S81 · 388d4fc204db43c0c98dc8ecbe4a34678d843dd3 | netlist-from-s81.patch |
| 网表初版 · 7eb89ae4c3f13f0cd1eb89a2cd41ded3f275b91d | netlist-from-preview1.patch |
| 第五大功能 R2 · 492d7c5206a1536cd6507fb6a12ae761f6fac612 | netlist-from-review2.patch |

未实测远端合并后的 main。仓库根目录可运行 python -I -B -X utf8 product/intake/verify.py。需要 Python 3.11+ 和 Node 24，首次安装前端依赖和 pypdf 需要对应软件源。也可先将本包 CostPilot/brain/pdf_reader.zip 复制到本地仓库 brain/，保留许可证。脚本构建临时运行包并执行自检、单元测试、安装破坏测试和组件回放，不发 Release。工具脚本 lcsc_read.py 只在明确选择联网时另行运行。

## 网表接口

同源 /api/intake 使用 op=custom。action 支持 examples、modules、enet、build、verify、compare、native、stock。build 的 spec 只允许 width、height、qty、csv。verify 逐字节检查严格原件。compare 核对外层文件清单、工程内部文件、项目摘要和两种已知的未编辑询价模板，另报 byteMatch 和 legacyQuote，不作为来源认证。用 spec 复算工程，验证时不信任外部传入的布局、金额和检查结果。stock 根据 spec 绑定板上物料。旧方案使用 op=stock 和 saved。首次响应 form 为三份询价清单，后续 proof 为 Base64 ZIP，复核签收需带同一 ZIP、reviewHash、reviewer 和 confirmed=true。该状态是操作者声明，无外部认证。不要把含客户信息的原件、API 凭证或报价传入仓库。

以下保留旧功能接口说明，构建脚本已纳入新入口。

## 构建

使用 Python 3.11+、Node 24。依赖安装需要包源或现有缓存。在新工作树中执行，输出目录使用空目录。若已有依赖和前端 node_modules，可跳过相应安装步骤。product/rc1 为 S81 历史构建入口。

    Copy-Item -LiteralPath "$pkg/CostPilot/brain/pdf_reader.zip" -Destination brain/pdf_reader.zip
    npm ci --prefix frontend
    node frontend/node_modules/typescript/bin/tsc -p frontend --noEmit
    node frontend/build-studio.cjs
    python -I -S -B -X utf8 product/intake/build.py ../output .

预置 pdf_reader.zip 内含 pypdf 6.21.4，缺失时将最后一个参数替换为含该版本及许可证的 site-packages 目录。构建器只生成运行包，交付包另含五份参考工程、方案、报告与补丁。

## 复测

    $app = Join-Path $pkg 'CostPilot'
    python -I -S -B -X utf8 "$app/start.py" --check
    python -I -S -B -X utf8 product/intake/test_install.py $archive
    foreach ($suite in 'intake','plan','sheet','pcb','delivery','custom','stock') {
        python -I -S -B -X utf8 "product/intake/test_$suite.py" $app
        if ($LASTEXITCODE) { throw $suite }
    }
    python -I -S -B -X utf8 product/intake/intake_offline.py $app
    $repo = (Get-Location).Path
    $tmp = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))).FullName
    foreach ($suite in 'plan','sheet','pcb','delivery','custom') {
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

## 询价验收 R2

允许先收录已绑定料号的现货报价，兼容性未逐件确认时整组不计价。同一单据、选料与费用完全重复的档位不能签收。完成对账后，报告 byRef 以位号列出三档链接、凭证文件和分摊金额（分）。外置 quote_desk.py 为离线表格导入工具，需配合交付包中的询价表和原件使用。
