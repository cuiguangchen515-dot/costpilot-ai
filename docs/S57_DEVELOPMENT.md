# CostPilot AI · S55–S57 联合开发

2026-12-27　基线 64878da　分支 develop/s55-57　离线开发通过　Muse 原生验收待做　release=false

## 从 S54 回存件继续

- S55 在工作台增加保持功能比价。限定可还原的 CP42 模板、项目大陆品牌表、同一套数和同一本地美元价格快照，固定接插件、电容、限流电阻及全部通道。只允许 10 kΩ 电阻组换料，复核标称值、引脚网络、布局、原理图和备料量。默认最低额定耐压 75 V。低于门槛、缺价或库存不足的候选不参与排序。平价保留原料。品牌归属不代表制造地。
- S56 允许在三路回存件末尾添加一级低通、两级低通、二分压或红灯。采用受控指令选项，不调用模型。逐项核对原引脚网络及扩路基准的原料号。重新布局整板，原坐标可能移动。按四路基准单独评估换料，预算过低时不给确认。确认需重算，记录绑定回存件、输出件、条件与两段价格。只验证一致性，不认证报价。
- S57 使用工程回读坐标显示单通道原理图，切换通道并点击位号可查对应料号和型号。支持导出、撤销、重做和重新复核。原始 S54 E 版可按内容指纹识别。重建副本不保留原工程图片、编辑历史和铺铜缓存。新板不继承原生 DRC 结论。

## 100 套元件参考价

| 条件 | 基准 USD | 结果 USD | 差额 USD |
|---|---:|---:|---:|
| 三路 FFL，最低 75 V | 12.9900 | 12.9900 | 0 |
| 三路 FFL，最低 50 V | 12.9900 | 12.7100 | −0.2800 |
| 新增 CH4 两级低通，原用料 | 12.9900 | 18.4100 | +5.4200 |
| 四路 FFLT，最低 50 V | 18.4100 | 17.8500 | −0.5600 |

选择 50 V 才允许由富捷 C2906982 换为风华高科 C115324。额定耐压由 75 V 变成 50 V，比较限于约定的最低门槛和标称电路功能。四路每套换 4 颗，100 套共 400 颗。快照单价分别为 0.0036 和 0.0022 USD。两者差额与合计差一致。未证明完全等规格替代。快照日期不同，库存、含税条件、PCB、贴装、物流和机械配合均未核实。boardQuote=INCOMPLETE，verifiedSavings=null，allowPurchase=false。

## 送验与复现

Muse 包 705129 字节，SHA-256 7626b6d889684a33de3b866f24baf30b5b81e92422f1538fd04ba09703985e2d。清单 114 项匹配。整套执行到 S50 后，自动审批因环境的 Visual Studio 遥测请求中断。解压目录以 Python -I -S -B 禁用第三方启动脚本，并用审计钩子禁止套接字、子进程及动态加载，分四组完整重跑 S46–S57，均通过。输出见 evidence99/accept57.txt。开发包附等效隔离入口。TypeScript 严格检查、生产构建、S48/S51/S54/S57 React 组件测试通过。组件测试使用接口输出模拟交互。

先在开发包根目录执行以下命令。前端命令需按 frontend/package-lock.json 安装依赖。生成 examples 样例的是本地测试，不是 Muse 回传。单独检查 examples 将返回 2，表示尚缺原生三件。验收必须使用工作台实际下载件，详见 00_START.md。

```
python -I -B run.py verify
python -I -S -B scripts/stage9/isolated57.py 48
python -I -S -B scripts/stage9/isolated57.py 51
python -I -S -B scripts/stage9/isolated57.py 54
python -I -S -B scripts/stage9/isolated57.py 57
python -I -B scripts/stage9/accept57.py cases local57
node scripts/stage9/ui57.cjs local57
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
```

增量 S57_delta.bundle 需已有 S54 基线 64878daecf9454b692b79e9aef136eee86e2b7db。仓库内执行 git bundle verify S57_delta.bundle 和 git fetch S57_delta.bundle develop/s55-57:refs/heads/review/s57。未推送 GitHub。回存件可能含编辑器内部标识，仅用于指定测试。

待 Muse 核对浏览器、原理图局部可读性、PCB 实际画面、双标签重开、双轮 DRC、飞线和两侧网表。目标 CP42_FFLT_H_G，18 件、36 脚、10 网。未覆盖任意外部工程、多层板或实物验证。
