# CostPilot-AI · Muse 修复复验

2027-01-01 ｜ 1.6.0-preview.4+review.6 ｜ release=false

**先看 00_复核结论.md，再按下列顺序测试。** 同一包只回传一次，CI、操作记录、原生证据、真实成本分别判定。严禁合并 main、发布、上 PyPI 或替客户下单。保留上轮原件，使用新目录。

## 1　核源码与 CI

按 Source/README.txt 核验增量，只推指定新审核分支。确认远端 SHA、树、Windows offline 和 Ubuntu passive-check 两个结果都属于本轮 HEAD。给出两个 job 链接，失败时保留首个失败步骤和原始断言。旧版 CI 和 Windows 上的命令复跑不能代替本轮云端结果。根因见 ROOT_CAUSE.md。

## 2　离线复跑

用短路径解压到空目录，准备 Python 3.11+ 和 ngspice 控制台。Windows 双击 00_Run_All.cmd，或执行 `python -I -S -B -X utf8 batch_review.py`。保留新生成的同级 CostPilot-Check-* 目录。20 个任务中 19 个应返回 0，空白凭证下 finish_review.py 必须返回 2。核对 failedTasks=[]、softwarePass=true，确认 test_modules.py.log 出现 C3 measured、rejected 22。不把这个结果当作用户验收。

下面所有命令在干净解压目录执行。用实际的同级目录替换 ../CHECK。所有现场材料均保存在该目录内。不要改包内文件。可先只生成空白表和本次样例。

```text
python -I -S -B -X utf8 field_session.py ../CHECK --prepare
```

## 3　必跑真实浏览器工作台，缺任一项列缺口

```text
python -I -S -B -X utf8 field_session.py ../CHECK
```

打开终端打印的本机地址，进入「网表画板」。使用同一会话，按下表逐个导入新目录下的 JSON。该入口使用随包真实前后端，只给本次合成样本记时间、操作名、状态和归档摘要。不会记录请求正文或真实客户资料。随包 test_field.py 是接口单测，不能替代此项。

| 次序 | 实操 | 核验 |
|---|---|---|
| 1 | 导入 A.json，生成，切换 PCB / 原理图，高亮 CH_A 与 CH_B，查看现货核价。到「导出与复核」下载工程与评审包，后者保存为 A.zip | 两个三针接口、两路滤波、6 个位号，R22 为 3.3k。未匹配仿真模型应保留 NO_MODEL。不得承诺成本或电气精度 |
| 2 | 在「复核本次原包」选 A.zip | 回读一致 |
| 3 | 导入 B.json 或仅将 R22 改成 6.8k，再生成并保存 B.zip | 旧展示失效，板框、数量与网络不变，工程和询价指纹更新 |
| 4 | 保持 B 输入，用「复核本次原包」选择 A.zip | 拒绝旧版。不要使用「跨环境比对内容」代替这个步骤 |
| 5 | 同一入口选择 B.zip | 新包回读一致 |
| 6 | 导入 Open.json，点生成 | 明示单端网络 LOST，不得出现本次可下载工程或显示旧板冒充 |
| 7 | 导入 Lock.json，点生成 | 明示锁位间距不足，禁止本次导出 |

每一步查看工作台提示和终端，确认 events.jsonl 持续落盘。缺失事件不推定成功。发生异常保留原始记录并说明。不要把 A.zip 或 B.zip 放进原生证据目录。操作结束 Ctrl+C 停止本地服务。

**陌生项目另验。** 本轮试题是首次准备时随机生成的双路采样接口板，属于合成盲测。另请使用独立选取且从未参与开发的脱敏项目，记录资料导入、板框、生成、核价状态、指定改值、更新、回读和异常行为。仅真实独立项目完成后才能把 independent_project 记为 OBSERVED。无项目记 NOT_RUN。不得将合成测试当作陌生客户总验收。不要上传客户文件、浏览器存储或 HAR。

## 4　两板原生证据，只在副本操作

V33 对应 CP_GEN_7A4BFE40467E，Nine 对应 CP_GEN_58A4EA701DF4。上轮现场报告为 V4.1.128 两板全零，但收到的 ZIP 未包含原图、.enet 或 .epro2。优先找回当时保存重开后的导出文件及同期记录。无法确认同次来源时请按同一工程重测，不能复制 Cases 输入冒充返回件。两板各任选一条，能提供两类时一起保留。

- 路径 A。每板做 ERC、首轮 DRC、保存、关闭原理图和 PCB 两标签、同项目重开、第二轮 DRC、飞线检查。使用系统截图工具将完整窗口实际另存为 PNG，依次在 ../CHECK/V33 或 ../CHECK/Nine 内命名 erc.png、first.png、closed.png、reopened.png、second.png、nets.png。每张保存后切到文件管理器查看尺寸并重开确认。云端截图必须真正下载到跑脚本的文件系统。必须同时看清工程名、对应计数和检查范围。截图含账号隐私时选路径 B。
- 路径 B。将同次保存重开的真实工程和网表下载到相应目录，固定命名 reopened.epro2、reopened.enet。填该目录 counts.json，保留 project。editor 填实际版本，observedAt 填带时区的 ISO 8601 实际观察时间。erc 依次填写致命、错误、警告、信息的数量。first 和 second 分别填写 [检查项总数,问题总数]，每轮标准均为 126 项与 0 问题。airwires 填飞线整数。saved、bothTabsClosed、reopenedSame 分别记录是否保存、两标签是否均已关闭、是否同工程重开一致，使用 true 或 false。不明填 null。未经观察不得补写零值。两次检查之间不得改板。

路径 B 校验工程绑定、原理图页、PCB 记录、网络与网表属性和逐脚连接。计数仍属操作者现场声明，导出件自身不能证明 DRC 结果。原件与输入字节相同会单列，须人工确认导出来源。重复照片、跨板文件、实测不合格须保留异常。两种路径收齐后最多为 PENDING_HUMAN。

## 5　报价和回传

只有 Supplier 内的独立附件用于询价，未经授权请勿外发。书面原件未齐，保留 INCOMPLETE、verifiedSavings=null。真实回件的处理步骤如下。

1. 收到真实原件后，在私有副本 Inbox 填 stock.csv、fees.csv。按询价附件填写 charges.csv 并放到 Inbox/proof 中，三档 fees.csv 的原件字段均须引用它和供应商原始单据，例如 `charges.csv|pcb.pdf|smt.pdf`。原件名使用小写英文、数字、下划线或短横线。不得用模拟报价或商城未明确含税的公示价填表。工程审核人逐位号确认 RFQ_RC/parts.csv 的兼容性。供应商回件不能替代人工兼容性核准。
2. 运行 02_Review.cmd，打开最新 Review-* 目录内的 index.html。无原件预期 INCOMPLETE、verifiedSavings=null。报价齐全后逐项核算实购数、阶梯和单价，对照 source-lines.csv 与 compare.csv 的位号及链接。每档 R1/R2 合并 200 件再加一次备损。按起订与包装向上取整，行金额四舍五入到分。整批合计包含物料、板费、贴片与插件、运费，以及开机、钢网、测试和其他杂费。共用料金额应一致。
3. 仅在真实凭证齐全且有权核图时，在工作台网表画板导入 RFQ_RC/input.json，进入现货核价，导入刚生成的 proof.zip。按原件核实后由实际复核者本人登记并下载 cost-review.json，放在工作副本 Signed 目录，再运行 02_Review.cmd。重新复算均衡减低成本，单位为整批人民币分。改价、换原件、跨日、伪造差价、少一项分摊都应阻断。若跨环境重打包导致哈希变化，请对新生成的同一 ZIP 重新核图。回执只是人工声明，不认证签署人或供应商身份。采购授权和发布状态始终为 false。
4. 公开原件缺口与签收分开。53 行器件台账要求手册原始 PDF、页码、摘要、电气、封装、脚序、日期及审核人。停售和未定规格不能签收。详见 AHT20_Compatibility.md。

在 ../CHECK/field.json 逐项记录 OBSERVED、INCOMPLETE、UNKNOWN、BLOCKED 或 NOT_RUN。synthetic_trial 只记合成样例。edited_project_old_archive_invalid 指旧评审包被拒，edited_project_old_quote_invalid 指实际旧报价被拒，两者分开。界面高亮核对、异常无导出需操作者本人观察。CI 每项都要另附链接和实际结论。

```text
python -I -S -B -X utf8 muse_collect.py ../CHECK ../Muse_return_CostPilot_Fix.zip
```

脚本写入后会重读 ZIP 并列出实际成员，不能覆盖旧包。逐个核对 receipt.json、Muse_return_Offline.zip、events.json 以及两板相应的六图或 reopened.epro2、reopened.enet、counts.json。若面板不全，工具只收整套六图。缺一份导出时不会打包孤立的另一份。请先补齐再用新文件名重新收集。退出码 2 表示已收集但仍有缺项或阻断，保留该 ZIP，说明缺口。0 只表示待人工复核。不能只回离线小包并声称原件齐全。

**随附文字** 请给出分支、HEAD、两个 CI 链接，7 步操作及异常提示、真实独立项目是否执行、两板采用的证据路径与实际结果、报价状态和未完成事项。勿上传账号、密钥、未经脱敏的客户材料。不要将回传 ZIP 推送到公开仓库。
