# CostPilot-AI

面向嘉立创 EDA 的低速双层小板评审工作台。从需求或接线表生成可回读工程，对同一块板的三档选料做含税费用复核。

**开发预览 1.6.0-preview.4+review.6**　｜　未发布　｜　尚未完成独立客户总验收　｜　release=false

## 全新克隆后运行

在仓库根目录使用 Python 3.11 或更新版本。下列命令只依赖标准库，不下载依赖，不要求 Key。

```sh
python -I -S -B -X utf8 product/intake/selfcheck.py
```

它实际生成并回读一个小板工程、校验归档、修改阻值、拒绝旧包和越界锁位，再确认缺报价时不能给出降本结果。预期 OFFLINE_CORE 的 checks 为 MATCH，quote 为 INCOMPLETE，open 为 47。这个样例未配置电气模型，simulation 为 NO_MODEL。该命令不启动图形界面、云端 AI 或原生编辑器。

完整构建和组件测试需要 Python 3.11+、Node 24、npm。第一次需要联网安装构建依赖。运行 `python -I -B -X utf8 product/intake/verify.py`。组合电路还需要 ngspice 控制台，可用 NGSPICE_BIN 指定可信程序绝对路径。实际工作台由独立评审包提供，Windows 双击 CostPilot/Start.cmd，其他系统可从包内执行 `python -I -S -B -X utf8 CostPilot/start.py`。默认离线。官方 AI 只使用 DeepSeek，需本机安全配置并显式同意。请勿提交密钥、供应商原件或客户工程。

## 验收表

| 能力 | 可复查结果 | 仍需验证 |
|---|---|---|
| 资料导入与规划 | 需求字段、三档方案与修改有回归用例 | 新客户未见项目及真实界面操作 |
| 工程生成 | 低速双层样例支持原理图与 PCB 回读，异常阻断 | 不保证任意来图自动布通 |
| 核价 | 100 块同板比价、单据分项、逐位号分摊、回执复算 | 缺同日含税原件，verifiedSavings=null |
| 原生交付 | 八模块 6 张图待签收。V33、九模块已有回读记录 | 后两板待独立 ERC、双轮 DRC、飞线及重开面板 |
| 模型范围 | 24 组接线及尺寸输入，10 组参考模型 PASS，14 组 PARTIAL | 不能据此声明芯片内部精度、整板实测或可制造性 |
| 分发 | wheel 开发包及文件清单本地校验 | 本提交远端 CI、客户验收及单独发布批准 |

## 三个复核案例

| 案例 | 操作 | 判据 |
|---|---|---|
| 100 块 RC 滤波 I²C | 按 [询价要求](product/intake/RFQ_FINAL.md) 核对三档，只有 C1 变化 | 每档 7 个位号，R1/R2 同料合计 200 件。缺单据或合计相差一分钱都不能结算 |
| V33 历史阻塞 | 运行 `python -I -S -B -X utf8 product/intake/test_route_failures.py .` | 首四次依次卡 GND、SDA、GND、V33。允许同网树接入后 39 焊盘、14 过孔、未连接 0。供电参考 29 项，含传感器仍 PARTIAL |
| 九模块组合 | 运行 `python -I -S -B -X utf8 product/intake/test_routes_active.py .` | 87 焊盘、33 过孔、41 项参考量。反相器错值应阻断。未取得独立原生面板证据 |

## 能力边界与复验

CLI 提供 9 个固定规格电路族。模块组合与自定义接线是另外两种输入方式。接线入口仅限已支持封装、2–40 个器件、最多 150 焊盘，矩形板框边长 18–90 mm、面积最多 5000 mm²。超出上述输入限制直接拒绝。未覆盖的电气模型标记 NO_MODEL 或 PARTIAL。内部检查不代替嘉立创 ERC/DRC、阻抗、等长、高速、热分析或生产签核。四层、六层不在本版通用交付范围。

[电气校验优先级与复现](product/intake/ROOT_CAUSE.md) · [统一复验流程](product/intake/MUSE.md) · [传感器替代边界](product/intake/AHT20_Compatibility.md) · [发布说明草稿](product/intake/PREVIEW_NOTES.md)

<details><summary>旧版说明与历史样本，仅作追溯</summary>

## 联合收尾 · 1.6.0-preview.4+review.2

[复测与证据要求](product/intake/JOINT_REVIEW.md) · AHT20 网表布局增加传感器下方避让，并加入一阶温湿度响应与 ngspice 对照。新版混合板为 CP_GEN_E19B720DB6F3。仅供评审，真实报价、手册审批、新版原生复验及独立客户验收待完成。旧版记录仅作历史对照。release=false。

## 采购复核

[回件填写、核价与复测说明](product/intake/SOURCING.md) · 100 块 RC 板支持分批导入供应商回件、共用料合并采购及差额拆分。温室板逐行对照公开标称与人工登记。当前无真实报价原件，未签收，禁止据此采购。

## 1.6.0-preview.4+review.1 联合复测

[验收清单及测量边界](product/intake/FINAL_REVIEW.md) · 限定双层低速板，尚未发布。源代码自检用 Python 3.11+ 和 Node 24，运行 `python -I -B -X utf8 product/intake/verify.py`。联合包另有独立复测入口，需要 ngspice。

| 案例 | 当前结果 | 放行前尚缺 |
|---|---|---|
| RC 100 块三档报价 | 空表按预期阻断，verifiedSavings=null | 含税原件与逐项复核 |
| 八模块混合板 | 34 项参考量达标，AHT20 已校准协议模型通过，整板 PARTIAL | 新版原生 ERC、双轮 DRC、飞线及回读 |
| 双路开关 | 修改 R1 后双图和仿真更新，旧报价被拒 | 全新真实客户验收 |

温室板 53 行中 45 行候选、6 行待定、2 行停售，采购核准 0 行。release=false。以下为既往版本记录。


> **未发布的评审分支** · [联合验收说明](product/intake/CLOSEOUT.md)
> 一键复测 `python -I -B -X utf8 product/intake/verify.py`（Python 3.11+、Node 24）。当前仅支持限定双层低速板。以下 S81 内容为历史基线。
>
> | 案例 | 可复核内容 | 待确认 |
> |---|---|---|
> | I²C 滤波板 | 7 器件，原生导出回读匹配 | 费用与兼容签收，第二轮独立截图 |
> | 四模块组合 | 既有原生样例通过 | 不外推到陌生客户板 |
> | 双路分压滤波 | 两版原生工程回读及 ngspice 41 实跑通过，错值被拦截 | 双轮独立截图、客户盲测 |
>
> 未核价，未发布。不得据此直接生产。


## 网表画板与同板核价 · 1.6 评审版

面向低速中小双层板。可选模块或输入逐脚连接表，生成含原理图与 PCB 的可编辑嘉立创工程。尚未通过新板的原生 ERC、双轮 DRC、仿真或生产审核。release=false。

Windows，Python 3.11+ 和 Node.js 24。首次构建需要 npm 和 PyPI。仓库根目录运行：

    python -I -B -X utf8 product/intake/verify.py

[网表填写和核价](product/intake/NETLIST.md) · [构建与接口](product/intake/DEVELOPMENT.md) · [样例生成器](brain/custom_board.py)

| 输入样例 | 板框 mm | 器件 / 焊盘 | 本地未连 | 原生 DRC |
| --- | --- | --- | --- | --- |
| RC 滤波 | 32 × 22 | 4 / 8 | 0 | 未验 |
| I²C 温湿度接口 | 38 × 25 | 5 / 16 | 0 | 未验 |
| 双路指示开关 | 46 × 30 | 12 / 28 | 0 | 未验 |
| 四模块组合 | 54 × 34 | 16 / 45 | 0 | 未验 |

四模块 15 种组合按固定规则试跑。上限 40 器件、150 焊盘不代表该规模均可布通。另有非预置的串口转接回归样本。仅按输入连线核对，不推断任意电气功能。同板采购比价按同一天、数量、工艺和交期汇总含税物料及贴装等费用。真实三档单据未齐，禁止引用模拟差价。

## 历史试用版

**[Windows V1.0 RC1 · S81 试用版](docs/S81_CLOSEOUT.md)** · 支持离线工作台、受限自然语言修改、工程重开、参考核价与嘉立创工程导出。正式发布标志为 `release=false`。同一 LED 样例的两张 PCB 面板均显示 126 项、零问题、零飞线，完整操作顺序保留现场记录。整板报价不完整。

## 如何运行 RC1

- 已有 Windows 候选包时，完整解压并安装 Python 3.11+，双击解压目录内的 `CostPilot/Start.cmd`。使用前请看[使用说明](product/rc1/README.txt)。
- 从本分支克隆时，按[源码构建与离线自检](docs/S81_BUILD.md)生成同一候选包。仓库根目录的 `Start.cmd` 属于早期 BUS6 工具。
- 近期记录包括 [S67–S69 备选料与核价](docs/S69_CLOSEOUT.md)、[S70–S72 多轮指令](docs/S72_CLOSEOUT.md)、[S73–S75 原理图与 PCB 联动](docs/S75_CLOSEOUT.md)、[S76–S78 综合验收](docs/S78_CLOSEOUT.md)和 [S79–S81 打包说明](docs/S81_RC1.md)。

## 阶段记录

**[S64–S66 布局与四层工程](docs/S66_CLOSEOUT.md)** · CP66 四层样例原生结构、双轮 DRC 和四张单层图均通过。release=false。

**[S61–S63 MCU 最小系统](docs/S63_CLOSEOUT.md)** · LED 原生复核及工作台五项高亮补验通过。release=false。

**[S58–S60 有源信号板](docs/S60_DEVELOPMENT.md)** · [R1 样例验收通过](docs/S60_CLOSEOUT.md) · 双标签关闭重开后再次检查 126 项、0 问题、0 飞线。整板报价仍不完整。release=false。

**[V1.0 发布范围](docs/V1_RELEASE.md)** · S81 收尾，停止扩项。Windows 本地预览包入口为 Start.cmd。

**[S55–S57 联合验收](docs/S57_CLOSEOUT.md)** · 四路 FFLT 样例通过，双轮各 126 项、0 问题、10 网、0 飞线。[开发记录](docs/S57_DEVELOPMENT.md) · release=false。

**[S52–S54 联合验收](docs/S54_CLOSEOUT.md)** · CP42 D → E 样例通过。浏览器和独立双标签复开已补验。双轮 DRC 各 126 项、0 问题、7 网、0 飞线。功能变化暂停降本比较，整板报价 INCOMPLETE，release=false。[首轮复核](docs/S54_REVIEW.md) · [开发记录](docs/S54_DEVELOPMENT.md)

**[S49–S51 联合验收收尾](docs/S51_CLOSEOUT.md)** · D 版工作台及原生工程样例通过。PCB 双轮 DRC 各 126 项、0 问题。后续面板显示 8 网、0 飞线，两轮历史飞线读数未记录。真实报价 INCOMPLETE，release=false。[开发记录](docs/S51_DEVELOPMENT.md)

**[S46–S48 联合验收通过](docs/S48_CLOSEOUT.md)** · 整板报价模板、三版同条件试算、缺项拦截和重开复算通过。100 套模拟换料后，元件少 5 元，整板多 3 元。真实报价 INCOMPLETE，release=false。[开发记录](docs/S48_DEVELOPMENT.md) · [Muse 验收步骤](docs/S46_S47_S48.md)

**[S43–S45 联合验收通过](docs/S45_CLOSEOUT.md)** · CP42_TVL_H_G 原生图纸、预算回执和 28 脚 8 网均已核实。原理图检查全零，双轮 PCB DRC 各 126 项、0 问题、0 飞线。整板核价 INCOMPLETE，release=false。[开发记录](docs/S45_DEVELOPMENT.md)

**[S40–S42 收尾](docs/S42_CLOSEOUT.md)** · CP42_FVL_H_G 原生双轮 DRC 通过。11:07:41 和 11:25:00 各 126 项、0 问题、0 飞线。工程 7 网长度与两轮面板匹配。工作台展开散列截图缺失，整板报价 INCOMPLETE，release=false。

**[S40–S42 联合送验](docs/S40_S41_S42.md)** · 在独立 CP42 副本中采用德艺隆 C5160785，并按实际位号计价。三路示例在项目品牌表内达到大陆品牌 12/12。100 套参考元件小计 12.6600 → 12.2300 USD。封装长边为图纸推算值，机械配合与真实整板报价待核实。release=false。

**[S39.1 国产化选型复核](docs/S39_1_REVIEW.md)** · 工作台 69/69，CP39_FVL_H_G 原生 PCB 双轮各 126 项、0 问题，重开后飞线 0。双标签画面已补，原首轮飞线数未知。大陆品牌 6/12，另 6 个接插件未核实，纯国产被拦截。整板报价 INCOMPLETE，release=false。[送验步骤](docs/S39_BRAND.md)

**[S37–S39 联合验收通过](docs/S39_CLOSEOUT.md)** · 工作台首跑 38/40，补核两项后 40/40。CP39_FVL_U_K 原生双轮各 126 项，均 0 问题、0 飞线。已计价小计下降 23.55%，整板核价 INCOMPLETE，release=false。[原送验步骤](docs/S37_S38_S39.md)

**[S34–S36 联合验收复核](docs/S36_CLOSEOUT.md)** · 原送验版七项通过。自动检查 38/39，空模板提示漏判已复核。核价提醒位置与清理时机已修订并通过本地组件测试。接插件未绑定，整板报价未核实，release=false。

[混合板原生验收](docs/S33_CLOSEOUT.md) · [多路 RC 验收](docs/S30_CLOSEOUT.md) · [工作台复跑步骤](docs/S34_S35_S36.md)

**[S27 补验通过](docs/S27_SUPPLEMENT.md) · 四份最终工程浏览器回读与重复排版提示已核实 · 丝印显示原因待定 · 真实报价未核实 · release=false**

[上轮收尾](docs/S27_CLOSEOUT.md) · [原验收记录](evidence99/muse27.json) · [补验记录](evidence99/supplement27.json)

**[S22–S24 指定模板功能验收通过](docs/S24_CLOSEOUT.md) · 四份原生工程双轮 DRC 均为 0 · 最终回读由后端补验 · release=false**

[交测步骤](docs/S99_S22_S23_S24.md) · [复核记录](evidence99/muse24.json) · 真实降本待核实

**S19–S21 指定模板联合验收通过 · 四份主工程重开双轮 DRC 均为 0 · release=false**

[本轮结论与限制](docs/S21_CLOSEOUT.md) · [验收记录](evidence99/muse21.json)

四份主工程的 C17 越界已消除。ADC4 浏览器下载与工程报价记录恢复件一致。模拟及虚构手填样本修改前后金额均未变化，未验证真实降本。飞线数未显示。

[交测步骤](docs/S99_S19_S20_S21.md) · [四份主工程](evidence99/targets21.json)

- ADC4、ADC6、NODE4、NODE6 主工程从 V0 开始使用分区图纸与丝印整理。对照焊盘网络、填充前铜层和器件属性。S18 的 DRC 不继承。
- 本地指令支持分散通道及多个子句。统一预览、一次确认，拒绝重复、越界及不完整请求。仅支持既有八路滤波规格和确切候选型号。未运行在线模型。
- 当前工程和 V0 可按同套数、同日含税、同渠道及交付条件复算。未核实价格与候选适配，禁止采购。单个 JSON 包含对应工程、BOM 和计算明细，双版本对照时含两份工程。原始报价应留在本地。
- 交测前已运行 227 个单元测试、S15 50 步回归、S18 四组流程及 S21 60 步主工程验收。每组 20 项报价与归档异常拦截。浏览器 ADC4 修改前后摘要分别以 b9ea4a05c941、b440a4ae5276 开头，三套模拟均为 78 元，已从实际下载记录恢复两版并复算。

**S16–S18 联合验收归档 · 四份分区副本通过原生验收 · 仅模拟核价 · release=false**

[验收范围与遗留项](docs/S18_CLOSEOUT.md) · [回传核对记录](evidence99/muse18.json)

**主工程 C17 越界与末轮报价工程归档仍待补齐**

[联合验收操作](docs/S99_S16_S17_S18.md) · [冻结样本](evidence99/targets18.json) · [模拟比价结果](evidence99/lot18.json)

- S16 允许把编辑过的四层或六层 ADC 的八路滤波配置带入同层 NODE 模板。保留原件，独立输出。仅支持现有 3.3 V 采集模板。
- S17 重新分区并放大标注，逐引脚检查网络。工作台按工程坐标显示原理图与 PCB。新输出已校正内部 .epru 名称，旧交测包不变。
- S18 针对当前工程或选定副本进行同 BOM 两渠道分配。以整数万分之一元计算。每组只选择一家渠道，按起订量及适用数量范围取整，受包装和库存限制。每行计附加费，运费按用到的渠道各计一次。只覆盖两家渠道各一个有效价段，无跨组阶梯与组合优惠。导入模板不上传，凭证和料号映射待人工复核。实价及实际节省金额未验证。
- 离线检查共 62 步、6 份输出。S15 既有流程 50 步、19 项单元测试、14 个搜索断言、7 个静态渲染状态均通过。另核对 128 组穷举对照和每个样本 16 类错误报价。未做在线模型及实物验证。
- 源码恢复后在 frontend 依照锁文件安装依赖，使用 npm run typecheck 和 npm run build:studio。运行包根目录的 python run.py s18 verify 可验证冻结样本。开发环境在仓库根运行 node scripts/stage9/test_lot18.cjs 加 samples18 路径可复查分配计算。

**S13–S15 软件联合验收通过 · S15.1 浏览器搜索复验通过 · release=false**

[最终收尾结论](docs/S15_CLOSEOUT.md) · [原生工程](docs/S15_Muse_Result.md) · [工作台主流程](docs/S15_Workbench_Result.md) · [搜索补测](evidence99/search15.json)

本轮未证实真实同条件降本。三套实价仍为 INCOMPLETE，原生飞线数为 UNKNOWN。

**S10–S12 核心工程验收收尾 · 2026-12-23 · release=false**

[当前状态与接续](docs/S12_CLOSEOUT.md) · [四份原生工程复核](docs/S12_Muse_Result.md) · [工作台操作](docs/S99_S10_S11_S12.md)

离线长测及 RC、TIMER、BUS4、NODE6 指定样本通过。浏览器端完整操作证据待补，真实节省额未知。以下为原有阶段记录。


#嘉立创EDA AI生态热身赛

**开发预览 · release=false · 禁止直接用于下单或投产**

输入“画一块 3.3 V 转 1.8 V 的 LDO 板，尺寸 32×20 mm”，工具会先追问负载电流。补充 30 mA 后，程序校验用户原话、规格与库绑定，生成一份嘉立创 EDA 专业版 .epro2 评审工程，并报告位号、焊盘、网络和通道。用户可在编辑器里继续检查和修改。

CostPilot 面向需要控制成本、看懂电路并继续编辑的设计者。模型只能填受约束的参数表。程序负责检查、生成与核算。不支持的组合会被明确拒绝。

[目标验收表](docs/acceptance.md) · [本地历史与迁移](docs/provenance.md) · [CLI 与模型](brain/README.md) · [参赛说明](docs/competition.md) · [公开前检查](SECURITY.md)

## S9.8 桌面端只读核验

[文件夹工程与 CLI 使用说明](docs/S98.md) · [参赛材料核对](docs/competition.md)

读取本地 .eprj3 的索引、图页与 PCB，对照 .epro2 参照工程。可选连接官方桌面 CLI 检查活动板。[BUS6 桌面实测](docs/S98-review.md)已匹配 12 个位号、9 个网络名、107 段走线与 38 个过孔。真实文件夹与自动 DRC 待验证。无需密钥即可运行离线案例。

## S9.7 四层和六层 I²C 扩展板

[局部布局优化](docs/S97.md)在独立副本中对齐 C1，调整局部供电走线和过孔。BUS4 的几何评分升至 88.6，BUS6 升至 87.1。12 个参考规格在选用相应副本后均达到本地几何门槛。两份 S9.7 副本已完成嘉立创网页双轮 DRC 与画面复核，release=false。

## S9.6 工程可读性检查

生成、改件和撤销后自动读取工程几何，查看丝印、原理图标注、对齐、走线长度及过孔评分。支持导出局部文字修正副本。12 个参考规格中，采用修正副本后 10 个本地几何达标，BUS4 和 BUS6 仍拦截。LED、NODE6 文字副本已通过网页样本复核。[评分依据和复现步骤](docs/S96.md)

## S9.5 工程理解与修改

在工作台选 RC 低通示例并生成，点击「查看工程与修改参数」，输入「把 R1 改为 68 kΩ」。先查影响，再确认应用，可以逐步撤销。九个电路族可查询，RC 和 LED 的指定器件开放候选替换。S9.5 的 RC、LED 两项变更已完成样本复核。详见 [S9.5 范围与复现](docs/S95.md)。

## S9 对话设计

按下方工作台步骤启动前后端，打开 [对话设计](http://127.0.0.1:5173/studio)。选择 LDO 示例，点击发送，等追问后输入 30mA。核对原文依据，再点击生成并下载评审工程。也可以选择 3 套，先观察缺价，再主动勾选模拟单价查看方案差异。

[工作台配置与验证](docs/S9.md) · [独立验收清单](scripts/stage9/muse.md)

## 五分钟离线体验

安装 [Python 3.12](https://www.python.org/downloads/) 与 [Node.js 24](https://nodejs.org/)，确认两者在 PATH 中。在仓库根目录执行以下命令。无需部署网页、安装 Python 包、配置模型密钥或登录 EDA。Windows 可用 py -3.12 替代 python。

```sh
python --version
node --version
python -X utf8 examples/run.py
```

五项均符合预期时退出 0。每次运行在 outputs 下新建目录，正例保留工程和 result.json，拒绝及缺价案例只保留 JSON。案例可单独运行。

| 案例 | 命令 | 预期 |
| --- | --- | --- |
| [追问负载再生成](examples/01-ldo/) | `python -X utf8 examples/01-ldo/run.py` | NEEDS_INPUT → GENERATED，5 个器件，12 个焊盘 |
| [RC 截止频率换算](examples/02-rc/) | `python -X utf8 examples/02-rc/run.py` | GENERATED，1060 Hz，8 个焊盘 |
| [四层 I2C 模块](examples/03-bus4/) | `python -X utf8 examples/03-bus4/run.py` | GENERATED，12 个器件，49 个焊盘 |
| [缺少物料价格](examples/04-cost/) | `python -X utf8 examples/04-cost/run.py` | QUOTE_INCOMPLETE，三档总额为空 |
| [超出参考规格](examples/05-unsupported/) | `python -X utf8 examples/05-unsupported/run.py` | UNSUPPORTED，零工程 |

如需查看工程，在嘉立创 EDA 专业版中隔离导入本轮生成的文件。先确认工程名称唯一，检查原理图和 PCB，再重铺铜区、检查网络并执行完整 DRC。保存后关闭两个标签，重开并复查。保留异常记录，避免覆盖原件。文件检查成功时原生 DRC 仍为 NOT_RUN。

## 架构

| 层 | 职责 |
| --- | --- |
| brain/providers、source、dispatcher | 离线 Mock 与可选 DeepSeek，结构化需求、原文定位、追问、有限重试和单次调用许可 |
| brain/core_tools.py | list_circuits、validate、generate、cost_tiers。先校验后生成，跨轮或修改参数后许可失效 |
| scripts/stage4 至 stage89 | 受约束的电路、布局、布线、模板适配与工程回读。多层板使用固定参考组合 |
| scripts/stage810 至 stage814 | 对照网表、铜线和原生通道，独立记录兼容性阻断 |
| backend、frontend | FastAPI 服务与 React 工作台，提供原理图、PCB、三档核算及复查入口。S9 网页与命令行共享参数校验和生成器 |

## 已验证能力与限制

- 当前命令行清单有 9 个电路族、12 种参考配置。运行 `python -X utf8 brain/main.py list_circuits` 可查看详细范围。只支持所列规格，四层和六层按样本验收。
- 本地十题 Mock 通过，历史 DeepSeek 单模型十题第二轮符合预期。首次网络故障记录保留。本公开版未重新调用付费模型。模型接入与模拟、工程结构检查和编辑器实测各自记账。
- RC、LDO、TIMER、AMP、LED、MCU 可核算三档物料估算。板框与装配存在差异，当前仅称“方案差异”。同功能、同板框、同层数、同保护底线及同交付口径均确认后才允许比较优化。缺价不按零元计。价格来源、日期和时效须复核，禁止据此下单。
- [KiCad ZIP 直导](docs/compatibility.md) 仍有原生通道缺失。S9.5 的 RC、LED 改件样本已验收。自动视觉评分的通用校准、多模块自由组合及桌面完整读回仍待验证。没有 Allegro 导入或实物电气性能结论。

## 可选工作台

在本机两个终端分别从仓库根目录启动。建议先为后端建立并激活独立 Python 3.12 虚拟环境，依赖安装需要联网。只在本机使用。

```sh
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

访问 [工作台](http://127.0.0.1:5173/) 或 [成本页](http://127.0.0.1:5173/cost)。启动网页不会自动联网调用模型。历史阶段脚本依赖特定交付目录、专用工具或私有原件，勿直接对个人工程执行。

## 许可与贡献

原创程序采用 [MIT](LICENSE)。第三方库资料、裁剪的 KiCad 几何和示例数据见[来源与许可范围](docs/third-party.md)。请提交可复现的用例、预期结果和实际结果。请勿上传密钥、私人工程或账号截图。

</details>
