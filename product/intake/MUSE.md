# CostPilot-AI · Muse 统一复验

2027-01-01　｜　候选 1.6.0-preview.4+review.5　｜　仅供评审

本次一次接收、一次回传。三类结果分别登记。未知、未运行、条件通过、内部回读和界面模拟均不能写成实机或客户验收通过。请勿合入 main、打标签、发 Release、上传 PyPI、购买元件或修改已验证的原工程。

## 第一步　离线回归

将原包解压到短路径，备好 Python 3.11+ 和 ngspice 控制台。保持原目录干净，私件与现场截图都放在外面。Windows 双击 `00_Run_All.cmd`，也可在解压目录运行 `python -I -S -B -X utf8 batch_review.py`。默认不连接账号。

本版共 19 项。18 项应返回 0，空白资料的 finish_review.py 必须返回 2，failedTasks 应为空。即使 softwarePass 为 true 也只说明软件回归符合预期。失败时保留同级 CostPilot-Check-* 下的原始日志。上版 18 项回执不通用。

## 第二步　工作台与核价

1. 另复制一份私有工作副本。Windows 双击副本里的 CostPilot/Start.cmd。请独立选一块从未给开发者看过且已脱敏的双层低速板。用 CSV 或 .enet 导入，核对板框、位号、网络和锁位，生成并下载原理图和 PCB，重读评审包。通过浏览器实际操作记录界面和后端响应。无合适项目时填 NOT_RUN。此项是独立试用，真实客户总验收尚未启动。
2. 用明确的原值和新值修改一处 R/C，核对新工程和新询价表。重新导入前一版评审包，必须拒绝。另试单端网络、锁位超框和缺 ngspice。失败时不得下载本次无效工程。工作副本的 Customer 目录也支持脱敏输入与 request.json，运行 04_Joint.cmd 输出改动前后文件和回读结果。仅标记 REHEARSAL_ONLY。
3. 仅 Supplier 内的独立询价附件面向供应商。只询价不下单。未经授权不要发送。100 块、38 × 25 mm、两层、三个互斥方案，每个方案 7 个位号。C1 之外不换料。工艺、交期和地区待供应商确认并逐档一致。查阅 Precheck/Quote47.csv 和 Precheck/Panel53.csv。
4. 收到真实原件后，在私有副本 Inbox 填 stock.csv、fees.csv。按询价附件填写 charges.csv 并放到 Inbox/proof 中，三档 fees.csv 的原件字段均须引用它和供应商原始单据，例如 `charges.csv|pcb.pdf|smt.pdf`。原件名使用小写英文、数字、下划线或短横线。不得用模拟报价或商城未明确含税的公示价填表。工程审核人逐位号确认 RFQ_RC/parts.csv 的兼容性。供应商回件不能替代人工兼容性核准。
5. 运行 02_Review.cmd，打开最新 Review-* 目录内的 index.html。无原件预期 INCOMPLETE、verifiedSavings=null。报价齐全后逐项核算实购数、阶梯和单价，对照 source-lines.csv 与 compare.csv 的位号及链接。每档 R1/R2 合并 200 件再加一次备损。按起订与包装向上取整，行金额四舍五入到分。整批合计包含物料、板费、贴片与插件、运费，以及开机、钢网、测试和其他杂费。共用料金额应一致。
6. 仅在真实凭证齐全且有权核图时，在工作台网表画板导入 RFQ_RC/input.json，进入现货核价，导入刚生成的 proof.zip。按原件核实后由实际复核者本人登记并下载 cost-review.json，放在工作副本 Signed 目录，再运行 02_Review.cmd。重新复算均衡减低成本，单位为整批人民币分。改价、换原件、跨日、伪造差价、少一项分摊都应阻断。若跨环境重打包导致哈希变化，请对新生成的同一 ZIP 重新核图。回执只是人工声明，不认证签署人或供应商身份。采购授权和发布状态始终为 false。
7. 公开原件缺口与签收分开。53 行器件台账要求手册原始 PDF、页码、摘要、电气、封装、脚序、日期及审核人。停售和未定规格不能签收。详见 AHT20_Compatibility.md。

## 第三步　独立分支、CI 与分发

用 Source/README.txt 核验增量历史和目标 SHA。仅由 Muse 使用既有 Deploy key 将核验后的提交推送到指定的新分支，禁止强推和合并。另从该分支全新克隆，运行 README 第一条命令及完整构建测试，记录两个 CI job 的链接和实际状态。工作副本内可执行 `python -I -S -B -X utf8 release_preview.py CostPilot ../preview-out`，目录须未存在。检查预览 wheel 的 RECORD、安装与启动。未运行填 NOT_RUN。

## 第四步　嘉立创原生复验

只使用 Cases 中 CP_GEN_7A4BFE40467E（V33）和 CP_GEN_58A4EA701DF4（九模块）的独立副本。请勿重画原 RC 板或改动原工程。记录编辑器版本、导入警告、工程名和时间。每板核对 ERC、首轮 126 项 DRC、保存并关闭原理图和 PCB 两标签、同工程重开、第二轮 126 项 DRC 和飞线数。面板看不完整或检查项数未知则写 UNKNOWN。导出 .enet 和 .epro2 留在私有目录，用工作台对照相同输入回读。已有历史导出不能代替新面板。

在本次 CostPilot-Check-* 下建 V33、Nine 两个目录，分别放 6 张完整原始 PNG，文件名为 erc.png、first.png、closed.png、reopened.png、second.png、nets.png。不得把单独 PCB 渲染图作为面板。复验图必须使用实际新时间。可用 `python -I -S -B -X utf8 native_receipt.py V33 ../CostPilot-Check-实际目录/V33 --out ../V33.html` 做人工核图，九模块改用 Nine。八模块另有私有核图页，保持待人工签收。

## 最后　只回传一份

将 field.template.json 复制到本次 CostPilot-Check-* 目录，命名为 field.json。仅填写 OBSERVED、BLOCKED、INCOMPLETE、UNKNOWN 或 NOT_RUN。OBSERVED 只表示有现场记录。请在回复文字中附 GitHub 分支、提交哈希、CI 链接及现场异常。不要发 Key、私钥、账号资料和未脱敏客户材料。

从干净包根目录执行下行命令，把目录名换成本次实际值。

```text
python -I -S -B -X utf8 muse_collect.py ../CostPilot-Check-实际目录 ../Muse_return_CostPilot.zip
```

回传只收离线日志包、受限的现场记录和符合要求的两组六图。缺图登记为 INCOMPLETE，登记齐全仍为 PENDING_HUMAN。若只有离线结果或收集失败，直接回传 Muse_return_Offline.zip 并说明现场缺口。不要把原生私图或整份验收包推入公开仓库。
