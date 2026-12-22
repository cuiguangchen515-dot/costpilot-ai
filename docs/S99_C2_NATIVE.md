# S9.9 C2 原生复核

本次只为联网 RC 的原生回传增加诊断入口。保留原有严格比较，源工程、已验收样本及导出文件均不改写。release=false。

在从 C2 恢复的独立工作目录中，将回传包的 results 目录放在仓库根目录。请勿覆盖已有结果。使用 Python 3.12。

```sh
python -B scripts/stage9/flow99.py native-live
python -B scripts/stage9/flow99.py native-live-audit
python -B -m unittest discover -s brain/tests -p test_native_view.py -v
```

- 第一条为原有严格检查。重开后保存的活动层从顶层切换到底层时，仍会报 DESIGN_DRIFT_after。
- 第二条为只读诊断。导入前记录须与原设计严格相符。重开后仅当存在一块 PCB、两侧各只有一条 PCB.ACTIVE_LAYER、记录没有附加字段、选择值为有效的整数顶底层、且除填充缓存外其余记录全部相同时，才会继续复核。走线、焊盘、器件、真实层定义、规则、其他视图差异均不豁免。
- 接着检查上下层 GND 填充路径、网表、引脚、器件关联、项目标识和 PDF 格式。遇到其他漂移仍失败。VIEW_LAYER_CHANGED_ONLY_PENDING_MANUAL_DRC 表示已定位到活动层差异，严格结果保持原样。退出 0 仅说明诊断完成，仍需人工看两轮原生报告及实际图面。
- 诊断不校验 PDF 内容真实性，不从缩略图推断飞线数，不替代原生运行。一次检查的通过不代表所有电路族或制造条件均满足。
