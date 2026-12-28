# CostPilot AI · S61–S63 MCU 最小系统

2026-12-28 · 分支 develop/s61-63 · 基线 444b39535e82fa0aa61896f816d079a6892f2389 · 开发自检通过 · Muse 浏览器与嘉立创原生验收待回传 · release=false

## 样例与范围

本轮选择沁恒 WCH CH32V003J4M6，立创编号 C5346354，作为国产品牌 MCU 样例。固定 42 × 29 mm 双层板，外部 3.3 V，内部时钟，C1 为 100 nF、C2 为 1 µF。J2 按 MCU 侧 RX、TX 排列，J3 引出 SWIO 与 GND，J4 引出 SCL 和 SDA。J2、J4 需要共用 J1 地。I²C 两路各有 4.7 kΩ 上拉。固定拓扑、专用封装与约束指令，未接入实时大模型或在线核价。未编写固件、验证实物性能、连接器机械配合、板厂工艺或全 BOM 产地。

| 物理脚 | 使用端口 | 网络或功能 | 停用同脚端口 |
|---|---|---|---|
| 1 | PD6 | UART_RX → J2.1 | PA1 |
| 2 | VSS | GND | — |
| 3 | PA2 | ADC_IN → J5.1 或 LED_IO → R3.2 | — |
| 4 | VDD | V33 | — |
| 5 | PC1 | SDA → J4.2 | — |
| 6 | PC2 | SCL → J4.1 | — |
| 7 | PD1 | SWIO → J3.1 | PC4 |
| 8 | PD5 | UART_TX → J2.2 | PD4 |

S61 按物理脚分配角色，不允许别名绕过占用约束。SWIO 保留。未用同脚端口需在固件中保持高阻。没有独立引出 NRST 和外部晶振。表内为样例选择，未枚举芯片所有复用功能。

S62 生成嘉立创原生符号、八脚焊盘、两层布线和 GND 铺铜边界。复用旧模板的原生记录结构，重建引脚编号、封装名称及轮廓，去除原 SO14 多余记录。SOP8 焊盘为本项目草案，间距 1.27 mm，中心跨距 5.40 mm，焊盘 1.65 × 0.60 mm。加 1 脚丝印标识。过孔采用 0.52 / 0.86 mm，除异网检查外还专门检查同网过孔与焊盘边界，避免把导通当作可制造依据。导出后核对元件关联、网络、走线端点、跨层通路、标注和规则。双面 GND 填充由嘉立创重建。

S63 提供「生成 ADC 采样板」「PA2 改为状态灯」「PA2 改为 ADC 输入」等本地指令。预览、确认、撤销重做、设计记录、原样导出重开、按套数重新核价均可复跑。引脚表展示共脚关系和直连位号，PCB 回读可按网络查看焊盘和走线。导出新工程会保留旧版，不会继承其他工程的 DRC 结论。工作台仅支持重开原样导出件，嘉立创回存件由专用核验脚本读取。

## 本地结果

| 100 套 | 器件 | 引脚 | 网络 | 走线 | 过孔 | 已计价小计 | 缺价 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ADC 输入 | 10 | 26 | 8 | 46 | 8 | 9.7000 USD | 4 种 |
| LED 状态灯 | 11 | 28 | 9 | 46 | 8 | 8.5300 USD | 5 种 |

LED 方案移除 J5，新增 R3 和 D1。仅 U1.3 的功能切换，其他 MCU 引脚不变。两版整板均为 INCOMPLETE，MCU 自身也缺参考价格。功能改变且缺项不同，不能计算降本。仅凭品牌和目录编号不能证明整板国产化。

- 7 条占用冲突请求均被阻断。12 个工程故障覆盖焊盘网络、过孔尺寸与位置、SOP8 封装、符号、断线、网络标签、物料、铺铜绑定和缺过孔。过期凭证、改动过的原生文件、越界数量均被拒绝。两个样例的本地最小异网包围盒间距为 0.65 mm。该值仅描述脚本已建模的矩形，未计重铺铜。
- TypeScript 和工作台构建通过。一次组合命令的遥测请求触发自动审批拒绝，随后在禁用 Node 网络请求的独立进程中完成类型检查及生产构建。S60 原样生成两版字节一致，S60、S63 React 测试均通过。React 测试使用实际服务响应夹具和静态渲染，未替代真实浏览器。已人工查看回读坐标绘制的原理图和 PCB。
- 送验包 488726 字节，83 项校验通过，SHA-256 为 1a789fa55effa642d7fad2fa498e62379757e728224e2bdcac5a51f132508ef2。解压后 run.py test 通过。核验脚本对两份示例及记录匹配，缺原生三件时返回 2。尚未取得嘉立创 DRC、飞线、关双标签重开、回存工程与两侧 ENET 结果。

## 复跑

新建目录存放测试夹具。前端构建需要按 frontend/package-lock.json 安装依赖。已打包版本运行无需联网或 npm。

```
python -I -S -B scripts/stage9/accept63.py local63
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
node scripts/stage9/ui63.cjs local63/fixture63.json
python -I -S -B scripts/stage9/accept60.py local60
node scripts/stage9/ui60.cjs local60/fixture60.json
```

[送验步骤](S61_S62_S63.md) · [S60 收尾](S60_CLOSEOUT.md) · [发布范围](V1_RELEASE.md)

## 器件资料

- [沁恒 CH32V003 产品页](https://www.wch-ic.com/products/CH32V003.html)
- [沁恒 CH32V003 数据手册 V1.4，镜像 PDF 第 13 页，正文第 11 页](https://www.vlsisystemdesign.com/wp-content/uploads/2024/01/Web01_CH32V003DS0.pdf#page=13)，用于核对 SOP8 引脚复用与封装顺序。
- [立创商城 C5346354](https://www.lcsc.com/product-detail/C5346354.html) 与 [C23162](https://www.lcsc.com/product-detail/C23162.html)，用于核对 MCU 与上拉电阻的型号，未将网页价格作为完整采购报价。
