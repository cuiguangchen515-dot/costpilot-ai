# CostPilot AI · S58–S60 有源信号板

首版历史记录。原生验收阻断与新版使用说明见 [S60_R1.md](S60_R1.md)。

2026-12-28　基线 5243fe9　分支 develop/s58-60　开发自检通过　Muse 原生验收待完成　release=false

## 使用边界

CP60 是一个 58 × 45 mm、双层、固定拓扑的设计样例。工作台用明确的本地指令切换标称增益。没有调用 DeepSeek。元件由项目模板和公开资料选取，PCB 使用固定布局布线，不支持任意有源电路自动布局。没有验证实物性能、器件产地、连接器机械配合或可生产性。原理图、封装与 PCB 是待原生复核的工程草案。

| 模块 | 接口与元件 | 核验重点 |
|---|---|---|
| 供电 | J1、C1、U1、C2、R1、D1 | VIN5、V33、GND 分开，LDO 输入与输出各 1 μF |
| 信号调理 | J2、R2、C3、U2、C4、R3、R4、R5、J3 | 输入 RC、同相运放、100 nF 去耦、串联输出电阻。仅讨论高阻负载、线性区的理想增益 |
| 独立指示 | J4、R6、R7、Q1、D2、R8 | MOS 管只控制板载 D2，门极下拉。没有外部负载驱动接口 |
| 无源滤波 | J5、R9、C5、J6 | 独立的第二条输入通道，和其他模块共地 |

两倍版反馈电阻 R3 为 10 kΩ，三倍版为 20 kΩ，R4 保持 10 kΩ。按 1 + R3/R4 得到标称增益，实际输出受供电、频率、幅度与负载限制。生成新版本后比较实际读出的几何数据和 BOM。原理图用同名标签跨区连接，必须在嘉立创复核命名合并。SOT-23 三脚由已有五脚封装按引脚位置派生，焊盘和阻焊尺寸仍需原生及器件资料复核。

## 料号和价格

- U1 [ME6206A33M3G / C35259](https://www.lcsc.com/product-detail/C35259.html)，按 [M3 引脚表](https://datasheet.lcsc.com/datasheet/pdf/00a931ea5812401db7950eedda7f24a7.pdf) 的 1 地、2 输出、3 输入。
- U2 [SGM321BYN5/TR / C5152062](https://www.lcsc.com/product-detail/C5152062.html)。按[厂商手册第 3 页](https://www.sg-micro.com/rect/assets/4904b7ef-dcb3-4c7c-8a4f-814aa8120464/SGM321_SGM358_SGM324.pdf) 的 B 型，1 输出、2 负电源、3 正输入、4 负输入、5 正电源。不可按无 B 型的序号替换。
- Q1 [CJ2302 / C2910175](https://www.lcsc.com/product-detail/C2910175.html)，[厂商手册](https://www.jscj-elec.com/gallery/file/AD-CJ2302.pdf) 对应 1 栅、2 源、3 漏。
- 新增无源候选为风华 [C115325](https://www.lcsc.com/product-detail/C115325.html)、[C136589](https://www.lcsc.com/product-detail/C136589.html)、[C93816](https://www.lcsc.com/product-detail/C93816.html)、[C2846678](https://www.lcsc.com/product-image/C2846678.html)。其余沿用项目目录。仅使用公开资料确认候选，没有把页面上的零散价格写入旧快照。

100 套 G2 只计入 14.6400 USD，6 种缺价。G3 只计入 14.2800 USD，7 种缺价。R3 换为快照未覆盖的 C136589，不能把缺价当作 0，且两版功能不同。整板报价 INCOMPLETE，verifiedSavings=null，allowPurchase=false。

## 核验与复现

- 原生包重新解码后校验 25 个器件、55 个引脚、15 网、89 段走线和 19 个过孔。逐层连通图含 GND 和 AMP 换层，不依赖自动铺铜补通。矩形包围盒检查所得异网最小间隔 0.35 mm，仅限当前走线、焊盘和过孔，未覆盖铺铜、阻焊、全部制造规则或仿真。
- 85 个可见标注通过现有碰撞检查，检查了回读坐标示意图。6 项故障分别改动走线、过孔、焊盘、原理图线段、料号和引脚名，均被拦截。TypeScript、生产构建及 S57、S60 React 组件测试通过。React 使用真实接口夹具，尚待浏览器现场复核。
- Muse 包清单 81 项，440340 字节，SHA-256 为 40663836e124c39815d464f9dbb93457af6ffb927b01f3bc2fc205b65377b8cf。解压后运行三组本轮测试通过。示例双工程和记录通过检查器，缺原生三件时实测返回 2。无需把开发包交给 Muse。
- 开发包提供工作台源码及前端锁文件，构建前按 frontend/package-lock.json 安装依赖。S60_delta.bundle 以 S54 收尾 64878da 为基线，覆盖 S57、预览版和 S60 本次增量。未推送远端。S60 通过后按 V1_RELEASE.md 核对 GitHub，另行交付去重包。

```
python -I -S -B run.py test
python -I -S -B scripts/stage9/accept60.py local60
node scripts/stage9/ui60.cjs local60/fixture60.json
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
```

以 00_START.md 的实际下载件与嘉立创原生回传作为验收依据。examples/ 是本地生成件，不含原生检查结果。
