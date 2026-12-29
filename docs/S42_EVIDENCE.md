# CostPilot AI · S40–S42 补证复核

> 历史记录。重开后复检已于 11:25:00 补齐，见[最终收尾](S42_CLOSEOUT.md)。

2026-12-27　CP42_FVL_H_G　双轮验收待补重开后复检　release=false

## 判定

补证 ZIP 的 CRC 正常，清单 9/9 通过。原送验包与首次回传的离线复跑结果和 evidence99/muse42.json 完全相同。原理图检查全零，两份 PCB 检查面板各显示 126 项、0 问题、0 飞线。两份检查都早于本次重开。当前没有材料证明重开后运行了新一轮检查。[给 Muse 的最小任务](S42_Muse_Final_Check.txt) 已替代上次整份补证清单。

| 北京时间 | 证据 | 复核 |
|---|---|---|
| 10:51:57 | 首次回传文字 | 原首轮无原图，未单独验明 |
| 10:53:22 | drc2.pdf | 原第二轮结果，11:06:59 才留档 |
| 11:06:45 | schematic_drc.pdf | 致命、错误、警告、信息均为零。两条信息日志为开始与完成 |
| 11:07:41 | drc1.pdf | 补测首轮，11:07:45 留档 |
| 11:08:09 | closed.pdf | 工程树可识别，仅余开始页 |
| 11:08:44 | reopened.pdf | 原理图激活，旁边可见 PCB 标签图标 |
| 11:09:37 | previous391.pdf | CP39_FVL_H_G 同屏显示两标签，补验当时的打开状态已确认 |

检查时间来自面板，关闭与重开采用 PDF 创建时间换算为北京时间，不能精确确定点击时刻。S39.1 的右侧属性面板遮挡部分图纸，标签标题有截断。此图补足双标签可见性，无法追溯 12 月 26 日首轮飞线数。

## 画面和工程核对

原生原理图中，低通、分压和 LED 三路按行排列，信号从左至右。J1/J2、J3/J4、J5/J6 与 PCB 行序一致，位号清晰。第三路 J6 标注 TAP3，与 LED 阳极对应。PCB 上 C11、R23 和 D31 附近的网络文字较密，放大后可辨认。三路样例可读，未评估复杂板。

两份 PCB 面板都只露出缩写的 CP42 标签。对原回传 after.epro2 的 PCB LINE 线段按网络累加长度，按面板精度取至 0.1 mil，七网均与两份面板相符。GND 为 4094.3，IN1 至 IN3 各 418.3，OUT1、OUT2、TAP3 各 501.0 mil。该交叉核对支持工程一致性，不能证明会话连续或历史检查顺序。

工作台 V1 展开散列画面仍缺。原始下载件 SHA-256 已与回执核对。100 套参考元件小计 12.6600 → 12.2300 USD，降约 3.40%。项目品牌表大陆品牌 12/12，批次产地、接插件机械配合及真实整板成本未核实。整板报价 INCOMPLETE，verifiedSavings=null。

## 离线复跑

使用 Python 3.11+、PyMuPDF 和 Pillow。将补证包和首次回传放在存档解压目录。保留原包，存档只附两张原生 PNG，不重复分发包含账号的页面。

```
python -B scripts/stage9/audit_s42_evidence.py Muse_S42_evidence.zip Muse_return_S42.zip
python -B scripts/stage9/test_s42_evidence.py Muse_S42_evidence.zip
```

复跑输出见 evidence99/supplement42.json。退出 0 仅表示读包分析完成，当前 sequence 为 MISSING_FRESH_POST_REOPEN_DRC。5 组测试通过，含 8 个异常字段用例。预检工具不替代画面复核。Git 增量从 487b759 起，仅保存在本地分支 develop/s40-42，未推送。
