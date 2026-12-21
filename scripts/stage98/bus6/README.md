# S9.8 在 Windows 读取当前 CP98_BUS6

2026-12-21 · release=false。仅在自己已打开工程的电脑执行一次。这个独立诊断包不需要旧 RC 包、工程文件、API Key、管理员权限或 Gateway 扩展。需要 Python 3.10+，日常运行不用 Node.js。

1. 保留现有现场。点选 CP98_BUS6 的 PCB 标签，确认是二维编辑页。等待页面稳定。不要重导、保存、重铺、切模式或改动任何设计。
2. 将 ZIP 全部解压到本机新的可写短目录，双击其中的 Start.cmd。执行期间保持 EDA 内当前标签不变。程序优先定位已运行的 lceda-pro.exe，其次使用默认安装位置。若要求路径，只能填本人确认的官方程序完整路径，不确定就直接回车。若出现额外授权或写入要求，请停止。
3. 把同目录新生成的 Return_S98_BUS6_*.zip 发回本对话。阻断也保留原包，先停，不要自动重跑。若未生成 ZIP，只发脱敏错误码，别发路径、账号或完整终端记录。

## 读什么

只运行官方 doctor、session list、invoke --code-file read.js。不会启动外部服务或创建、关闭会话。按唯一标题或索引名选择可见会话。若只有一个无路径窗口，允许在该窗口先读当前文档与工程身份。必须为 CP98_BUS6 且活动 PCB 属于它，才读取位号、网络名、线段与过孔数。读前读后复核项目、文档与标签身份。不会向外部服务器发送报告。回传包只含 report.json 和 SHA256SUMS.txt，排除会话 ID、路径、工程 UUID、端点、原始日志与实际字符串列表。

## 判定

- NO_CONNECTION 表示内置 CLI 未连上该编辑器。保留窗口，先核对程序是否来自同一安装、用户与运行权限。NO_VISIBLE_SESSION 或 AMBIGUOUS_SESSION 表示找不到唯一目标。无需重导。
- invoke=RETURNED 仅表示固定脚本返回。NOT_PCB、WRONG_PROJECT、FOCUS_CHANGED 或 API_ERROR 会阻断。SUMMARY_DIFF 仅代表所读字段有差异，不能据此判定电路有错。
- CLI_BUS6_SUMMARY_MATCH 要求连接及版本匹配、目标身份检查和四项摘要通过。预期 12 个位号、9 个网络名（均逐项比对）、107 个线段、38 个过孔。版本未知保留独立摘要结果并阻断。只对比摘要，不核验逐焊盘连接、完整布线、原件同一性、.eprj3、DRC、参赛资格或投产。
- 该诊断独立于原 RC 验收。结果不替代原文件夹与文档 UUID 检查。首次运行无需手工执行其他命令。供开发者复验时可在独立副本使用 python -B test_probe.py（需要 Node.js，仅模拟）。

参考 https://prodocs.lceda.cn/cn/api/guide/cli.html
