# S81 R1 回传复核

2026-12-29　1.0.0-rc.1 维持预览，release=false。R1 已补齐工作台全图。余下 Windows 实际双击和本轮嘉立创原生验证两项。应用、LED 输入、报价和版本均未改动。

## 证据

- 输入与回传摘要见 evidence99/review81r1.json。送测包清单 21 项、本轮回传 5 件、ZIP CRC、两张 PNG 分辨率、画布边界和输入摘要均已复核。在空目录用随包原始候选和 10 件导出重跑 verify81.py，输出与 replay.log 逐行一致。
- Muse 在 Linux、Chrome for Testing 151.0.7922.34、缩放 100%、1440 × 1200 下打开 100 套 LED 工程。日志显示 11 件、28 脚、9 网，控制台与页面异常为 0。
- 原理图画布 1104 × 767，图框完整。PA2、LED_IO、R3、D1 可辨，U1 内部引脚小字需放大查看。PCB 画布 1106 × 779，42 × 29 mm 板框完整。U1 位号右侧与底层竖线重叠但仍可辨，预览不显示网络名或铺铜。嘉立创中需独立核对丝印和覆铜，无法从这张预览判断制造层有无问题。
- Windows 和嘉立创均记 NOT_RUN。缺失材料与测试失败分开记录。整板同日含税报价保持 INCOMPLETE，verifiedSavings=null。先前记录见 docs/S81_REVIEW.md。

## 复核命令

在源码根目录提供原始两包，执行以下命令。输出应与 evidence99/review81r1.json 相同。截图可读性为人工判断。

```
python -I -S -B product/rc1/review81r1.py CostPilot_S81_Muse_R1.zip Muse_return_S81_R1.zip
```

## 现场补验

使用 CostPilot_S81_Local.zip。操作见 product/rc1/field/00_README.txt。无需重做工作台全流程，两个环境可分开回传。准备和收集脚本在 Windows 中文空格路径用命令行试跑。缺件测试列出 3 个原生文件与 10 个截图名。另用 S63 历史原件做回归，3 件均触发同内容提示，未指定的测试文件未入包。脚本不会自动上传或更改发布状态。

- Windows 需要干净环境下首次双击、停止和二次双击的事实与画面。
- 嘉立创需要本轮隔离导入、原理图检查、双侧 ENET、双面 GND 重铺、保存并关闭两个标签、重开、两轮 DRC 和飞线、回存工程及画面。文件结构相符只说明结构核验通过。
