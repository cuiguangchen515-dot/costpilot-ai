# CostPilot AI · 嘉立创原理图工作台

Windows 1.3.0-sch.2　|　2026-12-29　|　release=false　|　离线预览

## R1 复验重点

本版从原理图回传日志修订。原版缺封装导致均衡档 25 条、低成本加蜂鸣器档 28 条致命错误。R1 对每个位号写入器件和实例的封装引用，并嵌入候选封装。导出前从原生记录读回引脚、封装和焊盘。旧 .plan.json 可用，旧 .epro2 不会自动改写，请保留另存。

- 均衡档为 25 个元件、15 条网络、73 个已连端点、34 个本方案未接脚、118 个焊盘。低成本加蜂鸣器档为 28 个元件、16 条网络、79 个已连端点、32 个本方案未接脚、122 个焊盘。
- USB-C 改用 GCT USB4125 候选。A12、B12 为地，新增 SH 外壳接地，4 个槽焊盘同号。原信号映射保留。板厚、槽孔方向和尺寸必须结合实际连接器核准。该图纸建议板厚 1.00±0.10 mm，当前需求尚未核实。不要直接按常用板厚制作。
- 模组 41 号脚由 9 个同号焊盘表达。天线净空、散热过孔、开窗、钢网、装配和工艺规则仍待布局阶段验证。本次仅原理图。
- 未使用的模组 IO、AHT20 NC 及未用的 TPS62160 PG 逐脚给出未接原因，NO_CONNECT 仅用于这些明确的情况。未插入虚拟负载或删除引脚。芯片启动脚电平及 PG 处理仍须复核。
- 候选封装仅供原理图评审。U1、J1、U2 和 U3 依据器件图样建模，AHT20 焊盘延伸量为设计假设。通用无源件、SOT23 开关管、SOD123 二极管、按键、直插排针、蜂鸣器及电感等采用待确认的几何尺寸，不能作为具体料号的官方库。需复核极性、实际针序、额定值及封装。请勿通过改规则跳过原生检查。

### 资料索引

- USB4125 工程图第 1 页 https://www.mouser.com/catalog/specsheets/GCT_USB4125_Product_Drawing.pdf
- ESP32-S3-WROOM-1 图 11-1 https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf
- AHT20 尺寸图第 1 页 https://cdn.sparkfun.com/assets/d/2/b/e/d/AHT20.pdf
- 嘉立创专业版属性与孔定义 https://prodocs.easyeda.com/en/format/primitives/symbol/attr/ 和 https://prodocs.easyeda.com/en/format/primitives/reference/t-hole-def/

## 一次完整操作

1. 解压后双击 CostPilot 内的 Start.cmd。无需密钥。在「项目资料」确认需求并生成方案，也可以进「电路方案」打开 demos/greenhouse.design.json 或上轮保存的 .plan.json。
2. 检查所选档位与引脚。点「嘉立创原理图」再点「生成原理图」。当前支持 ESP32-S3-WROOM-1、AHT20、I2C OLED、按键、LED、蜂鸣器、UART 和 SPI 排针。固定 5 V 支持低成本、均衡档。外部稳压 3.3 V 仅支持低成本档。高可靠性优先档、未映射的客户 BOM 或未知器件应停止导出。
3. 在预览中点绿色网络或选择 SDA，查看同名端点。用「下载 .epro2」取工程，用「下载网络清单」取可追溯 JSON。网络清单含方案指纹、器件、未用脚、端点、提醒及工程 SHA-256，不含客户需求原文。另存 .plan.json 才能恢复需求和修改历史，请妥善保管。
4. 用「复核本地工程」选择刚下载的 .epro2。它会根据当前方案检查位号、数值、管脚、符号关联、封装引用、焊盘几何、未接标记和单段网络端点。最多 1.5 MB，仅适用于此工作台的原理图结构。编辑器重排、改线或新增图元可能超出检查范围，不能以此判定电路正确性。
5. 在嘉立创 EDA 专业版中将 .epro2 导入为独立测试工程，检查器件能否移动、属性能否编辑、同名网络能否跨段高亮。电脑上若已有同名工程，请改用隔离副本。关闭标签前确认保存。修改后的原生工程另存，工作台不会自动吸收外部修改。
6. 回到工作台，提交「SDA 改到 GPIO6」等指令后重新生成。切档、修改和撤销会重新计算，未提交的编辑不参与生成。离开原理图标签再返回时可重新生成。

## 能力边界

同一张图纸按电源、主控、总线与本地外设分栏，使用可编辑符号和显式命名网络。内嵌评审用候选封装，未生成 PCB，也未绑定采购料号。ESP32-S3 主控按模组细分，最终后缀须确认。USB-C 受电端、OLED 排针、开关、保护和蜂鸣器驱动按逻辑连接表达，实际引脚、供电、保护器件及初始参数待工程人员复核。未使用的脚保留供复核。引脚电气类型使用被动占位，原生 ERC 不足以验证电气兼容。成本仍按方案级的物料包估算，不会自动核定展开后的每个元件。真实报价 INCOMPLETE，禁止直接投板。

## 器件资料

- Espressif ESP32-S3-WROOM-1 引脚图 https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf
- 奥松 AHT20 引脚及去耦 https://www.aosong.com/userfiles/files/media/Data%20Sheet%20AHT20.pdf
- TI TPS62160 DGK 引脚及典型应用 https://www.ti.com/lit/ds/symlink/tps62160.pdf
- SY8089 系列 SOT23-5 https://www.mouser.com/datasheet/2/306/SY8089AAAC-3223250.pdf
- TI USB-C CC 说明 https://www.ti.com/lit/an/sdaa284/sdaa284.pdf

以下保留前两项功能的使用说明，其中版本号指各模块的原始验收版本。
