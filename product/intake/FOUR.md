# CostPilot-AI · 四项合并复核

**2027-01-01　｜　1.6.0-preview.4+review.4　｜　release=false**

## 一次测试

在 Windows 上把干净的压缩包解压到短路径，准备 Python 3.11+ 和本地 ngspice 控制台程序。若 ngspice 未加入 PATH，请将 NGSPICE_BIN 设为其绝对路径。双击 `00_Run_All.cmd` 或在解压目录运行 `python -I -S -B -X utf8 batch_review.py`。先看 Joint.html，离线过程不联网。报价、客户资料、核图回执都放在另一处，向干净目录临时添加文件会破坏清单。

本版应运行 18 项，17 项应返回 0，空白资料的 finish_review.py 应返回 2 并阻止发布。只回传同级 CostPilot-Check-* 中的 Muse_return_Offline.zip。检查 summary.json 内 softwarePass 为 true、failedTasks 为空，再比对 supply.json 和布线日志。上版 16 项的回执不沿用作本版全量验收。

如只复跑电气矩阵，可执行 `python -I -S -B -X utf8 test_supply_matrix.py CostPilot ../supply-new.json`，输出路径须尚不存在。四项交叉检查用 `python -I -S -B -X utf8 four_checks.py`。这些命令在解压后的补验包根目录运行。源码仓库有新增脚本和公开目录数据，私有回传、历史记录、固定工程和询价明细只在对应交付中使用。

## 报价

板型固定为 38 × 25 mm RC 滤波 I²C 板，三档每档 100 块，只有 C1 选料不同。方案名不构成已确认的价格或可靠性排名。已按每档分别合并 R1、R2，各档这个料号用 200 件，其余每个料号用 100 件，备损和包装倍数另计。不能把三档合并成 300 块取阶梯。

- Supplier/CostPilot_Supplier_RFQ.zip 仅含询价资料，不含客户项目、私有截图、代码或令牌。提供 BOM、插件单列、位置参考、费用模板和库存模板。未发出、未下单。
- Precheck/Quote47.csv 列出 21 个兼容性确认、8 个现货阶梯价、3 份同日含税工艺和交期凭证、15 个费用及总额字段。3 份可以在同一正式报价单中按档列明。
- 使用另一份解压副本，依 SOURCING.md 在 Inbox 登记同日人民币含税原件，核对工艺、地区、交期、插件、钢网、运费、税、起订、备损和整单总额。真实采购地区与交期由供应商确认。执行 `python -I -B -X utf8 procurement.py`。仅可在独立副本中登记人工兼容性和审核资料。未经确认保持 verifiedSavings=null，公开商品页和模拟测试数据不能充当凭证。
- 嘉立创提供[制板](https://www.jlc.com/)与[贴装](https://www.jlc-smt.com/)计价入口，商城料号链接在询价表中。

## 器件

Precheck/Panel53.csv 逐位号关联实际引脚、网络和来源。public_match.json 收录 27 个项目商品和 4 个仅供规格比较的型号。45 行候选共 22 个商品，商城身份和选取的目录参数已比对。未核实采购库存、制造商全部图纸、额定值和公差，工具不会替人填写手册 PDF、页码、散列和签字。Parts/review.csv 仍为原始待核准台账。

| 位号 | 本轮检查 | 仍需确认 |
|---|---|---|
| U1 × 2 | 两版均未连接模组焊盘 28、29、30，对应 IO35、36、37。N8R8 仅作参考 | 固件容量、PSRAM、天线净空与准确后缀 |
| F1 | VBUS 至 FUSED，C49073022 标注 1 A 保持、2 A 跳闸 | 启动浪涌、保护目标、工作温度降额 |
| D1 | 1 接 VIN、2 接 FUSED。C84034 标注 40 V、1 A | 峰值输入、压降、散热、极性 |
| D3 | 1 接 V33、2 接 BZ_N，独立于 D1 评估 | 有源蜂鸣器是否需要续流、关断脉冲和极性 |
| Q1 | 1 接 GATE、2 接地、3 接 BZ_N。蜂鸣器公开工作电流 30 mA | 门极最低驱动、启动电流、温升及国产要求。C20917 仅对照 |
| U3 × 2 | C503357 所列 AHT20 已停售。两版 2 至 5 脚分别为 V33、SCL、SDA、GND，C6 为 10 µF，R1/R2 各 4.7 kΩ | AHT20-F 仅供评估，核实焊盘、避让、敏感面、上电时序、协议兼容性后再改版并重新做原生检查 |

U2 两方案按独立引脚表校验连接。来源包括 [TI TPS62160](https://www.ti.com/lit/ds/symlink/tps62160.pdf)、[矽力杰 SY8089AAC](https://www.silergy.com/zh/download/downloadFile?ftype=note&id=3757&type=product)、[乐鑫模组手册](https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf#page=12)、[奥松 AHT20-F](https://aosong.com/userfiles/files/media/AHT20-F温湿度传感器说明书中文版%20A3-202407%281%29.pdf#page=9)。

## 测量范围

- Evidence/Supply.json 含 24 组接线与放置输入的电路、阈值和测量。531 项参考测量在范围内，10 组 PASS、14 组 PARTIAL。旧版 Evidence/JointRun.json、Cases/*.result.json 和 Mixed/ 下文件保留原始记录，V33 的最新结果见 Evidence/V33.current.json。单独重建 V33 的工程 SHA-256 与归档输入相同。
- 18 组 J1 板新增共用电源测试。3.3 V 叠加 1 kHz、10 mV 峰值激励，串联参考源阻抗 0.35 Ω。按电路配置加入滤波、总线开漏、传感器等效负载、LED 驱动和 UART 双向参考负载。board_draw_a 取 10.5–12.5 ms，排除 C1 与外部主机功耗。board_feed_peak_a 取供电源负向峰值。没有提取铜箔寄生、协议时序或制造容差。尺寸变体复用同一电气拓扑。其余 6 组保留原有模块参考测试。
- 按[奥松 AHT20 手册第 2 页](https://www.aosong.com/userfiles/files/media/AHT20%20英文版说明书%20A0%2020201222.pdf#page=2)的典型偏差，在 3.3 V、25 °C、50% RH、非凝露条件下注入 9 组偏差，经过 20 位编码、状态位、CRC 和解码。额外拒绝 4 个超出参考带的输入。典型值不作厂商保证上限。芯片内部敏感膜、热耦合、迟滞、漂移和真实校准精度未验证。
- Evidence/RC.power.json 另对询价板的 AHT20-F 做独立供电分析，未混用 AHT20 的内部行为模型。假定 3.3 V、电流负载 980 µA、两路 4.7 kΩ 上拉、开漏导通电阻 30 Ω，双线同时拉低 30 ms。标称 R3 360 Ω 下 VDD_F 最低约 2.558 V。将 R3 改成 1.2 kΩ 会越界。工况用于检查余量，未覆盖上电、极限负载或所有总线状态。

## 嘉立创证据与本人核图

八模块 CP_GEN_E19B720DB6F3 已核对六张原始 PNG 的 SHA-256。单独私发的核图页中，逐张核图后由实际审核人导出 JSON。不要把截图、签字或联系信息发到公开仓库。可以在解压目录运行 `python -I -S -B -X utf8 native_receipt.py Eight ../CostPilot_Eight_Review.html --verify ../CP_GEN_E19B720DB6F3_review.json`。这一步检查文件对应关系，不做身份认证，不自动发布。导入瞬间没有单独截图。

V33 对应 CP_GEN_7A4BFE40467E，九模块对应 CP_GEN_58A4EA701DF4。两组已核对回传工程、网表和 PCB 渲染图。六项面板结果来自 Muse 的现场报告，独立工程截图待补。优先取原图，不用重画。若原图确实缺失，可在原工程副本上重新记录，标注新时间，不把复测写成历史截图。

每板独立目录，依次放 erc.png、first.png、closed.png、reopened.png、second.png、nets.png，对应 ERC、首轮 126 项 DRC、双标签关闭、同工程重开、第二轮 126 项 DRC、飞线计数。保留工程名和完整面板。采用原始 RGB/RGBA 8 位非隔行 PNG。执行 `python -I -S -B -X utf8 native_receipt.py V33 ../V33 --out ../V33.html`。九模块将 V33 改为 Nine。签收后把 --out 及其路径换成 --verify 和回执路径。程序拒绝重复图、已知 PCB 渲染图和八模块原图串用。其他图片内容及跨工程归属须人工复核。

本次未合并、未发布。真实报价、正式器件核准、独立原生签收和真正的客户总验收都不能用软件通过替代。
