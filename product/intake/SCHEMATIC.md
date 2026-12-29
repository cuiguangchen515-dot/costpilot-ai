# CostPilot AI · 嘉立创原理图工作台

Windows 1.3.0-sch.1　|　2026-12-29　|　release=false　|　离线预览

## 一次完整操作

1. 解压后双击 CostPilot 内的 Start.cmd。无需密钥。在「项目资料」确认需求并生成方案，也可以进「电路方案」打开 demos/greenhouse.design.json 或上轮保存的 .plan.json。
2. 检查所选档位与引脚。点「嘉立创原理图」再点「生成原理图」。当前支持 ESP32-S3-WROOM-1、AHT20、I2C OLED、按键、LED、蜂鸣器、UART 和 SPI 排针。固定 5 V 支持低成本、均衡档。外部稳压 3.3 V 仅支持低成本档。高可靠性优先档、未映射的客户 BOM 或未知器件应停止导出。
3. 在预览中点绿色网络或选择 SDA，查看同名端点。用「下载 .epro2」取工程，用「下载网络清单」取可追溯 JSON。网络清单含方案指纹、器件、未用脚、端点、提醒及工程 SHA-256，不含客户需求原文。另存 .plan.json 才能恢复需求和修改历史，请妥善保管。
4. 用「复核本地工程」选择刚下载的 .epro2。它会根据当前方案检查位号、数值、管脚、符号关联和单段网络端点。最多 1.5 MB，仅适用于此工作台的原理图结构。编辑器重排、改线或新增图元可能超出检查范围，不能以此判定电路正确性。
5. 在嘉立创 EDA 专业版中将 .epro2 导入为独立测试工程，检查器件能否移动、属性能否编辑、同名网络能否跨段高亮。电脑上若已有同名工程，请改用隔离副本。关闭标签前确认保存。修改后的原生工程另存，工作台不会自动吸收外部修改。
6. 回到工作台，提交「SDA 改到 GPIO6」等指令后重新生成。切档、修改和撤销会重新计算，未提交的编辑不参与生成。离开原理图标签再返回时可重新生成。

## 能力边界

同一张图纸按电源、主控、总线与本地外设分栏，使用可编辑符号和显式命名网络。没有 PCB、封装和采购绑定。ESP32-S3 主控按模组细分，最终后缀须确认。USB-C 受电端、OLED 排针、开关、保护和蜂鸣器驱动按逻辑连接表达，实际引脚、供电、保护器件及初始参数待工程人员复核。未使用的脚保留供复核。引脚电气类型使用被动占位，原生 ERC 不足以验证电气兼容。成本仍按方案级的物料包估算，不会自动核定展开后的每个元件。真实报价 INCOMPLETE，禁止直接投板。

## 器件资料

- Espressif ESP32-S3-WROOM-1 引脚图 https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf
- 奥松 AHT20 引脚及去耦 https://www.aosong.com/userfiles/files/media/Data%20Sheet%20AHT20.pdf
- TI TPS62160 DGK 引脚及典型应用 https://www.ti.com/lit/ds/symlink/tps62160.pdf
- SY8089 系列 SOT23-5 https://www.mouser.com/datasheet/2/306/SY8089AAAC-3223250.pdf
- TI USB-C CC 说明 https://www.ti.com/lit/an/sdaa284/sdaa284.pdf

以下保留前两项功能的使用说明，其中版本号指各模块的原始验收版本。
