# CostPilot-AI　S10–S12 核心工程验收收尾

2026-12-23　｜　分支 develop/s10-12　｜　release=false

**结论**　以交测提交 0c32235、原生复核提交 5021af3 为依据，冻结本轮已测工程。本次仅更新收尾文档和离线复核工具。保留浏览器点击和实价缺口，不扩大到全产品验收。未推送 GitHub。

## 已核实

- 从原始验收归档恢复源码及迁移以来的 60 条提交，含 f6cd18d。Git 完整性检查通过。新增收尾提交在此基础上，迁移之前的原始本地记录未补造。
- Muse 完成 10 个离线需求、12 种配置、4 个组合副本及 RC 联动双改核价撤销。四份嘉立创原生工程共 66 个器件、221 个焊盘、13 个铜区。双网表与设计记录一致。8 份 DRC 页面每份检查 126 项、0 问题。四份第二轮画面飞线均为 0。关双标签重开来自操作记录。
- 重新生成 RC 双改件，Windows 与回传 ZIP 仅两个中央目录创建系统字段不同。两个内部文件连压缩数据均一致。原始交测与回传包仍按完整 SHA-256 校验。撤销后恢复原工程字节，第二项缺单位返回 NEEDS_INPUT 且两项均不写入。
- 用 React 组件静态渲染原始、双改和撤销三个状态，核对料号、频率、三档模拟金额及风险提示。撤销后标记内容与原始状态一致。未启动联网模型。

## 保留项

1. 真实同条件降本为 INCOMPLETE，verifiedSavingsCNY=null。冻结 C3A 与 C5 仍缺 J1/J2 绑定及三套同日含税报价。RC 双改演示的理想频率从 1061.033 降至 156.034 Hz，三个档位模拟总价各增 0.75 元，仅验证修改流程。
2. 真实工作台点击仍待补证。回传缺关键界面与界面导出，先前启动时自动审批拦截了 Visual Studio 遥测请求。静态渲染不验证点击行为或下载。
3. BUS4 原理图上部集中，后续可改善留白和阅读顺序。组合只覆盖 BUS 或 ADC 到同层 NODE。没有硬件、电气等效或下单验证。

## 恢复与复跑

将本收尾包解压到新目录。推荐 Python 3.12、Git。以下命令使用本地归档，不启动嘉立创或浏览器，不需要账户。

```text
git clone -b develop/s10-12 CostPilot_S12_Closeout.bundle CostPilot
cd CostPilot
git fsck --full
python -X utf8 -B -I -S scripts/stage9/replay_muse12.py ../CostPilot_S10_S11_S12_Muse.zip ../Muse_return_S10_S11_S12.zip
python -X utf8 -B -I -S scripts/stage9/close_rc12.py ../Muse_return_S10_S11_S12.zip ../rc_state.json
```

第一条 Python 命令以末行 MATCH 为准。第二条额外生成本地状态文件，已有同名文件时请换新名字或省略输出参数。若已有 Node.js 24 及 frontend 锁文件所对应的依赖，可另行执行下列命令复验静态显示。

```text
node scripts/stage9/render_rc12.cjs ../rc_state.json ../rc_render.html
```

## 下一阶段入口

优先补一条真实工作台操作链，保留需求、原始工程、模拟与缺价状态、修改预览、确认、重新核价、撤销、缺单位拒绝的画面与导出。补 BUS4 优化和同层组合副本的下载核对。已有四件原生结果仅适用于固定文件，无需重开 BUS6 轮次。具体证据见 S12_Muse_Result.md，原件摘要见 evidence99/muse12.json。
