# CostPilot-AI 联合复测 · 2027-01-01

**本次是一份开发预览，release=false。** 适用范围为已支持封装和明确接线的双层低速小板。请勿用于直接投产或下单。

## 一次检测

本版测试入口及证据状态见 FOUR.md。下文保留原联合回归操作。

1. 解压到短路径。使用 Python 3.11 或更新版本和 ngspice 控制台。若未加入 PATH，可把 NGSPICE_BIN 指向 ngspice_con.exe 的绝对路径。不要把报价、客户文件、令牌或截图放进空白测试目录。
2. Windows 双击 `00_Run_All.cmd`，也可在解压目录执行 `python -I -S -B -X utf8 batch_review.py`。程序校验清单，在临时副本中运行。整个流程不调用商城，不上传文件。结束后看同级 CostPilot-Check-* 中的 summary.json、各项日志及 Muse_return_Offline.zip。仅回传该小包。若启动前校验失败，不得删改清单，请重新解压。
3. 验收时检查 softwarePass、每个子任务退出码和明细。空白包没有供应商、客户和原生私件，finish_review.py 预期返回 2。此处预期阻断计入软件测试通过。其他任务均要求 0。即便 softwarePass=true 也不能发布。
4. 预览工作台直接运行 `python -I -S -B -X utf8 CostPilot/start.py`。如需 pip 试装，在空目录运行 `python -I -S -B -X utf8 make_wheel.py CostPilot ../cp-dist`，再运行 `python -m pip install --no-index --no-deps ../cp-dist/costpilot_ai-1.6.0.dev404-py3-none-any.whl`。之后执行 `costpilot --check` 和 `costpilot`。wheel 为开发预览，未上传 PyPI。仅在新建环境中试装，避免影响旧版本。

## 三个案例

| 案例 | 入口与复测 | 已见结果及边界 |
|---|---|---|
| 100 块 RC 比价 | RFQ_RC 三表，执行 `python -I -S -B -X utf8 rc_live.py` | 低成本、均衡、高可靠性优先共 21 行。8 个 SKU 中 C116693 每档净需 200 件，其他各 100。未填凭证时须拒绝给出降本。 |
| V33 失败板 | Cases/V33.csv，54 × 34 mm，温湿度、LED、UART | 原 4 次依次卡 GND、SDA、GND、V33。保持锁定和双层避让，切换接线顺序并允许接入同网其他点。修复后 14 器件、39 焊盘、14 过孔、未连接 0、内部最小间距 0.23 mm。本版新增 29 项参考测量，传感器内部未覆盖。 |
| 九模块组合 | Cases/Nine.csv，66 × 34 mm，全部勾选。另单选反相器，将 R20 从 4.7k 改为 36k，预期阻断 | 32 器件、87 焊盘、33 过孔、未连接 0、内部最小间距 0.2103 mm。41 项参考量满足范围，含通用 NMOS 反相器 7 项。100 pF 负载，理想输入，非厂商器件保证。AHT20 无内部精度模型，保持 PARTIAL。 |

Cases 中 V33 对应 CP_GEN_7A4BFE40467E，Nine 对应 CP_GEN_58A4EA701DF4。两板已收到另存工程与网表，内容一致。未收到规则检查面板原图。原生样例不能替代独立客户验收。

## 真实成本

商城公开页逐一核过 RFQ_RC/stock.csv 中的 8 个编号与型号。没有取得这批数量的含税报价。21 个位号兼容确认、8 份现货记录、18 项费用与条件仍待核对。截图中的制板估价属于另一块板，不能填入本次比价。

- 需要当地用户已授权的立创商城 Agent。说明见 https://www.szlcsc.com/news/16982.html 。在本机配置 LCSC_MCP_TOKEN，禁止发送或提交令牌。运行 `python -I -S -B -X utf8 lcsc_read.py` 查看商城声明为只读的查询字段。若没有只读工具，直接用官方客户端取原件。
- 在解压目录运行 `python -I -S -B -X utf8 rc_live.py 工具名 编号参数 数量参数`。只发送各 SKU 与数量。草稿及原始 JSON 在包外 RC-draft-*。程序只接受当日、明确人民币含税、精确型号、足量库存、合法起订与倍数、阶梯及有效期。若接口字段不同，可追加一个本机 JSON 字段映射。默认 root 为 structuredContent，支持点分路径与数组索引。键为 code、mpn、currency、taxIncluded、date、validTo、stock、moq、multiple、tiers、start、price。后两项相对于阶梯行。不解析模糊文本，不推断税率。实网字段尚未联调，草稿不自动签收。
- 供应商询价文本见 RFQ_REQUEST.md。请在独立工作副本对照原件填写 RFQ_RC，保留备损及共用件数量。按 SOURCING.md 复核。原件须同日、同地区、同交期、同工艺和同含税口径，且整批总额含物料、制板、贴装含插件、运费和其他费用并逐项对平。无原件时 verifiedSavings=null。
- 旧八模块核图见 Native_evidence.json。软件空白测试里的 MISSING 只表示未分发私人原图。导入时零告警为回传登记值，未见单独的导入瞬间原图。不能代替最终人工签字。

## 器件与交付边界

九模块 29/32 为候选，V33 为 11/14。未核准行不得下单。Q1、Q10、Q11 在明确标注 G/S/D 时才提示 CJK3400A（C96627），仍须核对焊盘及实际额定条件。J3 十针提示 C492409。J1、D1、U1 的处理意见见 Parts_notes.md。温室板仍为 45 行候选、6 行规格待定、2 行停售，0 行签收。

保留 9 个固定电路族，组合面板现有 9 个模块，任意组合和任意客户工程未全覆盖。联合包含 15 个基础非空组合、6 个扩展组合、3 个变尺寸输入和重复生成、3 个故障注入。专项复核与整包执行的状态见 00_复核结论.md。尚未启动真实客户验收，未合并、未推送、未定版视频、未发布。

## 最后放行顺序

先收齐报价与第五项人工核图签收，再由未参与开发的人带全新真实项目完成资料导入、需求确认、方案生成、成本分析、自然语言改参、双图更新、重新核价、嘉立创原生复查和交付回读。留存脱敏前后差异与结果，失败需明确定位，不得用演示样本顶替。总验收过后再合并 main、定版演示及发布。