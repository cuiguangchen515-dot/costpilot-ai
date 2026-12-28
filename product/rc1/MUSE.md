# CostPilot AI · S79–S81 最终候选包验收

只验附件中原始 CostPilot_AI_v1.0_RC1_Windows.zip。不要用 S78 样例充当新导出，不改程序、原工程或远端。release=false。不得下单或上传凭据。S81 是最后一个阶段。缺项按实际情况记 NOT_RUN、INCOMPLETE 或失败。

## 1　干净安装与启动

先解压外包。在包根目录保留原始候选 ZIP，再将它完整解压到当前目录，得到 CostPilot/Start.cmd。测试机优先使用干净 Windows 用户环境，记录系统、Python、浏览器版本、是否有 Node、安装目录及版本号。首次自检可使用下列 PowerShell 命令。

```
.\CostPilot\Start.cmd --check > selfcheck.log 2>&1
python -I -S -B verify81.py CostPilot > install.log 2>&1
```

确认 RC1 SELF-CHECK MATCH 和 CANDIDATE MATCH。请实际双击 Start.cmd，观察是否打开本机页面、页眉 V1.0 RC1、使用指南和五个页签，记录任何提示。按 Ctrl+C 停止并确认旧地址不再服务，再次启动，保留窗口。浏览器缓存不得替代首次加载。没有 Windows 时记录 Windows 双击未验，可用 Python 3.11+ 执行下列命令复核其余步骤。无需 pip、模型账号或密钥。

```
python -I -S -B CostPilot/start.py --check
python -I -S -B CostPilot/start.py --no-browser
```

## 2　同一候选包从空白走到重开核价

建立 exports 文件夹。保留 100% 缩放下关键视口截图，先等待回读或预览完成。不要修改导出内容。

1. 从「使用指南」点「进入 MCU 最小系统」。多轮修改「PA2 改为 ADC 输入 100 套」，预览后确认。核对 U1.3、J5.1 和 ADC_IN。核对品牌与用料，原方案 34.7800 USD。导出工程 adc.epro2 和原方案核价报告 adc.json。
2. 输入「PA2 同时接 ADC 和 LED」，核对冲突拦截和旧工程保留。用单句「PA2 改为状态灯」，先取消，再预览并确认。核对移除 J5、新增 D1 和 R3，撤销回 ADC、重做回 LED。导出 led.epro2 及设计记录 led-design.json。
3. 截取完整原理图和 PCB，检查可读性、网络和遮挡。选择 U1，再点 U1.3 · LED_IO。390 × 844 窄屏下放大 8 倍，原理图和 PCB 各拍一张。允许仅滚动外层页面，让画布容器顶边距屏幕顶约 220 px。目标是 PA2 黄色端点与对应白框焊盘。恢复桌面。
4. 在品牌与替代料区核对原方案 33.6600 USD，选仅换 C1 为 C6119883 的候选 32.8300 USD。导出 led.json 和复核 BOM led.csv。保持工程原件，不写回候选。
5. 刷新，用「重开 CP63」载入 led.epro2。核价后先对照 adc.json，应拦截，再对照 led.json，应恢复候选。导出 reopened.epro2 与 reopened.json。改为 200 套，确认后再对照 led.json。将 200 套标题与错误提示放在同一视口截图。重新核价，原方案 59.9600 USD。导出 led200.epro2 及原方案 led200.json。重开空文件应保留工程。
6. 另在「布局布线」重开 CostPilot/samples/four.epro2，选择 V33，确认全部层、内层 2 和底层为 11、4、0 段。简单检查有源信号板、混合信号板、多路 RC 页能加载。记录控制台和服务端异常。

```
python -I -S -B verify81.py CostPilot exports > exports.log 2>&1
```

## 3　嘉立创原生独立验收

使用刚导出的 led.epro2，在隔离空间导入，不覆盖既有项目。同名冲突请换空白工作区，不能复用 S63 历史回传。记录版本、开始时间、导入文件 SHA-256、工程名，另存至 native/。

- 查看原理图、PCB 和原理图规则检查，导出原理图及 PCB 双侧网表 schematic.enet、pcb.enet。检查 U1.3、R3、D1 等网络、图框、标注、丝印和引脚可读性。
- 双面 GND 重铺，执行第一次完整 PCB DRC，记录检查项数、时间、问题和飞线。保存，关掉原理图和 PCB 两个标签，记录已关闭状态。重新打开两张标签，执行第二次 DRC，再检查飞线和网络。导出 after.epro2。
- 每步保留时间顺序可辨的截图或 PDF。建议命名 schematic、pcb、schematic_drc、drc1、closed、reopened、drc_after。若检查项数不可见则记 UNKNOWN。缺少原生环境时不要模拟或编造结果。

```
python -I -S -B verify81.py CostPilot exports native > native.log 2>&1
```

脚本只验证回存工程、覆铜记录和网表结构。DRC、飞线、关闭重开及可读性需要真实画面。失败时保留原始文件及日志，不放宽规则。

## 回传

Muse_return_S81.zip 放事实记录、版本、关键画面、日志及 exports 十件。native 及截图可另分包，每包尽量小于 1 MB。无需重复回传候选程序或密钥。记录 Windows 双击、离线浏览器与原生验收各自结论，出现问题保留首次失败记录。不替项目负责人修改发布标志。
