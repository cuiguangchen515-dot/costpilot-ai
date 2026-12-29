# S9.9-R4.2 · BUS6 保存重开复核

本轮只使用 R4.1 已重铺的 CP99_R4_BUS6 测试副本。保留原板 CP98_BUS6 不动。无需重新导入 refs99 中的文件，也不要再次手动重铺。

## 操作

1. 完整解压到一个新目录。在嘉立创专业版的同一窗口里打开测试副本的原理图和二维 PCB，保持二维 PCB 在前台。只打开一个二维 PCB 标签。双击复核包的 Start.cmd。源码快照中对应的入口为 Start_R42.cmd。
2. 等待初测通过的提示。保存测试副本的 PCB，等客户端保存完成。仅关闭 PCB 标签，保留原理图。回到命令窗口按一次回车。先不要重开。
3. 看到已确认关闭的提示后，从同一工程的设计树重开该二维 PCB。等它加载完毕，回到命令窗口再按一次回车。检查过程中不要切换文档。
4. 只回传新生成的 Return_S99_R42_BUS6_*.zip。遇到 BLOCKED 也保留该回传，不需要重试或发完整工程。若保存时出现覆盖、冲突、更新网表等提示，请停止操作，不覆盖其他版本。

## 通过条件

工具会读取当前工程、PCB 标识和分屏标签树，检查 PCB 标签从有到无再到有。关闭时必须仍能读到其他标签，防止将空响应误判成关页。重开后再跑两轮原生 DRC，检查布尔结果和问题分组，并核对器件、焊盘网络、网络、线段、过孔、文档过孔原值以及各层填充计数。回传只保留状态和汇总，不含会话 ID、电脑路径、标签标题或文档源码。

- REOPEN_DRC_CLEAN 表示观察到了同一工程中 PCB 标签关闭和重开，重开后两轮 DRC 通过，受检字段和五层非空填充计数稳定。保存由操作者执行。脚本没有验证云端版本号、写盘事务或冷启动，也不能排除编辑器自动重建铜皮。
- INITIAL_DRC_NOT_CLEAN 或 INITIAL_FILL_MISSING 表示初测未复现 R4.1 的成功状态，脚本到此停止，不自动重铺。
- PCB_STILL_OPEN 表示关闭检查时仍发现原标签或二维 PCB。KEEP_SCHEMATIC_OPEN 表示未看到其他标签。TAB_API_UNAVAILABLE 表示分屏树读数不足。PROJECT_CHANGED 表示切换了工程。
- REOPEN_DRC_NOT_CLEAN、REOPEN_FILL_CHANGED、FIELD_DRIFT 或 LIVE_DIFF 均需保留报告定位。
- strict 单独反映精确字段比对。仅在会话公开同名本地 .eprj3 路径时检查文件夹，folder 单独判定。以上结果均不解锁发布，release=false。

接口参考 [分屏树](https://prodocs.lceda.cn/cn/api/reference/pro-api.dmt_editorcontrol.getsplitscreentree.html) 和 [标签页属性](https://prodocs.lceda.cn/cn/api/reference/pro-api.idmt_editortabitem.html)。