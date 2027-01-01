# 为什么保留 bias3_pp_a 断言

## 结论

修正程序执行顺序，保留负例的电气判据和阈值。原 CI 在模块测试的 mixed 电路负例中，期望检测 C3 旁路电流过低，结果先遇到了无法布线。这个错误与系统平台无关。

- 旧提交 63fbabd。见 [GitHub 失败步骤](https://github.com/cuiguangchen515-dot/costpilot-ai/actions/runs/53128975034/job/164520923994)。offline 成功，passive-check 在第 7 步失败。
- C3 从 10 µF 改为 1 µF，不改变封装和连接。custom_board.place 根据 10 µF、0805、V33/GND 识别传感器旁路件并优先靠近 U1。改值后，U1 中心由 (10,18) 移到 (10,14)，C3 由 (16,18) 移到 (26,22)。原始调用先搜索 7 种路径，失败后退出，没有触发仿真。
- module_bench.legacy_bench 为 C1 和 C3 分别建模。它只读取位号、数值、封装及脚网映射，不需要铜线和布局。对 0805 C3 的峰峰电流限制为 0.00105 至 0.00148 A。相同激励下原值测得 0.001256652 A，错值测得 0.0001256652 A，两者相差十倍。错值确实超出允许范围。整板含传感器时原值仿真仍为 PARTIAL。
- 现在先校验输入、封装、引脚与基本网络，再匹配模型并执行仿真，然后布局布线、检查缺铜和回读。回读后再次核对位号、值、封装、脚网和输入摘要。只复用同一输入的测量结果。将来若改用含寄生参数的模型，仍需增加布线后的独立分析。

## 回归依据

build、verify、compare、native 共用电气检查。有适用模型时，原生文件复核入口也需要 ngspice。现货询价草稿不生成工程，仍单独处理。NO_MODEL 和 PARTIAL 保留原标签。电气达标不能跳过铜线或几何检查。

原 test_modules.py 的 C3 断言、22 项负例及阈值均保留。增加同一批混合板错误在四种入口的原因一致性断言，记录真实布局与路由函数调用，要求电气负例都未进入几何阶段。另断言真实 ngspice 进程正常退出、该电流可测且低于下限。叠加单端网络先报网络，缺仿真器先报环境，不编造超限。test_route_failures.py 仍覆盖正常电气条件下的锁位、路径耗尽和缺铜拒绝。没有修改路由约束或把无法布线视作有效产出。

## 从源码复跑

在仓库根目录安装并配置 ngspice 控制台。下列输出目录应为新路径。

```text
python -I -S -B -X utf8 product/intake/test_modules.py . modules
python -I -S -B -X utf8 product/intake/test_route_failures.py .
python -I -S -B -X utf8 product/intake/test_field.py
```

本机复跑只说明这些命令对应的功能。新提交是否可在 Windows 和 Ubuntu 构建，请按实际 GitHub Actions 结果判定。
