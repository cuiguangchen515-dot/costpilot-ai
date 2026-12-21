# CostPilot-AI S9.9-R4.2 · 嘉立创原生工程深度接入

2026-12-21 ｜ 开发预览 ｜ release=false

此包基于 S9.8 的 Muse 离线源码快照 79670d6，已校验原包 216 项清单，并复核上次桌面探针 22e833b 的 BUS6 摘要与工程指纹。未取得 f6cd18d 完整仓库，包内不含它的 Git 历史。原始 S9.8 验收说明仅供追溯，当前命令见下文。包内 refs99 是固定的人工设计测试案例，不含用户真实工程。不能作为生产签核。

## 目前验证到哪里

| 验证 | 结果 | 限制 |
| --- | --- | --- |
| S9.8 基线 | 82 项本机重跑通过，原 BUS6 桌面摘要与参照一致 | 原报告未执行 CLI DRC |
| S9.9 离线 | 151 项通过，含 11 项 R4.2 重开测试 | EDA 调用使用 Node.js 模拟，未作本轮浏览器 UI 复测 |
| 目录工程 | 75 个本地历史索引共 86 个 PCB 条目，9 个有器件的 PCB 可读，75 个关联范围内为空，1 个仅有原理图，1 个缺少板卡归属已拦截 | 有历史副本，不能按独立设计数量计算 |
| 参照板 | RC、BUS4、BUS6 三组合成文件夹比对通过，12 个规格几何回归通过 | BUS4 和 BUS6 仅改文字的副本仍拦截，布局评分 88.6 和 87.1 |
| BUS6 原板 | CP98_BUS6 在 R3 的原生 DRC 未通过，现场面板记录 42 条连接性错误 | 未修改原板 |
| BUS6 隔离副本 | R4.1 首测失败，5 个区域均无填充。一次重铺后五层填充计数均为 1，连续两轮原生 DRC 通过 | 不能把首测的一个问题分组换算成具体错误条数 |
| 过孔读回 | 38 个过孔均符合四位小数网格，严格比较仍为 DIFF | 文件夹对照 NOT_RUN，未做生产签核 |

## 本轮复核

现场回传摘要和来源包指纹见 evidence99/bus6_r41_summary.json。R4.1 测试中器件位置、焊盘网络、网络名、走线和过孔读数稳定，重铺结果只适用于该副本和当次会话。查看 [BUS6_R42.md](BUS6_R42.md) 并运行 Start_R42.cmd 可只读复核保存重开。R4.2 初测通过，5 个区域仍有填充。关页检查返回 PCB_STILL_OPEN，无法区分旧标签仍在或仍有二维 PCB 标签。重开后两轮未执行，详见 evidence99/bus6_r42_summary.json。同工程文件夹联查和 Muse 综合复测待验。请勿用旧版 Start.cmd 或 Start_R4.cmd 代替本轮入口。

## 快速复验

Python 3.12、Node.js 24，在解压目录运行。每条均应正常退出。desktop 使用不存在的 results/desktop 目录，重复复测请解压到新目录。verify 会检查清单，输出文件放在 results 下。

~~~sh
python -B run.py verify
python -B run.py offline
python -B run.py catalog
python -B run.py desktop
~~~

仅持有最初的 Return_S99_BUS6 回传时，按 BUS6_README.md 操作，随后在本目录执行以下命令。请将示例路径替换成实际文件。检查回传的完整性和字段一致性，不能凭哈希证明发送人或实机来源。

~~~sh
python -B brain/review99.py "Return_S99_BUS6_示例.zip"
~~~

## 文件夹与桌面联查

只读取实际目录，不要将 epro2 改名。--pcb 为精确文件名，多板时必填。单独检查历史板时不传 --case。指定 --case 后强制对照包内冻结参照，可选 RC、BUS4、BUS6。--exe 仅用于本人已打开的对应客户端。传入 --index 和 --exe 时必须同时匹配会话路径和活动 PCB UUID。无路径会话可单独运行桌面脚本，无法据此认定与某个文件夹同一。

~~~sh
python -B run.py audit99 --index "工程/项目.eprj3" --pcb "PCB2.epcb2"
python -B run.py audit99 --case BUS6 --index "工程/CP98_BUS6.eprj3"
python -B run.py audit99 --case BUS6 --index "工程/CP98_BUS6.eprj3" --exe "官方客户端绝对路径/lceda-pro.exe" --drc
~~~

- 文件夹按索引、文档 UUID、图纸所属原理图和板卡关联。读取前后重算摘要。仅覆盖支持的已展开快照，重复记录、缺失归属、一个位号对应多个元件或重复焊盘号会阻断。未实现增量日志冲突合并。
- 现场核对位号、层、器件位置和旋转角、网络名、逐焊盘网络、线段的层与端点和宽度、过孔中心与内外径。按 mil 保留五位小数，端点反向等价，保留重数。文件夹另核对器件绑定、板框、铺铜区域和启用层。未覆盖全部库内容、走线弧段、盲埋孔层跨、填铜结果、完整原理图电气等价或规则配置。
- 发现差异时只输出缺失和多出数量。CLI 调用通过和规则通过单独判定。任何 BLOCKED 都不能签核。运行 DRC 前另做一次现场预检，核对布尔结果、详细分组及复读数据，不推测实际检查项数量。

## 同步 GitHub

本次未推送。目标为 cuiguangchen515-dot/costpilot-ai，预期 main 为 a51188a。sync_github.py 在临时目录克隆，按清单复制到 verified/s99，运行离线回归并在提交前后运行仓库公开检查。需 Git、PyMuPDF、已配置的 GitHub 隐私提交邮箱和现有 GitHub 写入权限。只对新分支 review/verified-s98-s99 推送，拒绝基线变化、分支已存在及清单不匹配。不会合并 main。首次命令只做预演，第二条会公开提交，请在有权限的环境使用。远端推送流程尚未实测。

~~~sh
python -B sync_github.py
python -B sync_github.py --push
~~~

## 接口依据

- [命令行客户端](https://prodocs.lceda.cn/cn/api/guide/cli.html)
- [器件焊盘](https://prodocs.lceda.cn/cn/api/reference/pro-api.ipcb_primitivecomponent.getallpins.html)
- [布线](https://prodocs.lceda.cn/cn/api/reference/pro-api.ipcb_primitiveline.html) 与 [过孔](https://prodocs.lceda.cn/cn/api/reference/pro-api.ipcb_primitivevia.html)
- [DRC 布尔结果与详细分组](https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_drc.check.html)
- [文件夹格式](https://github.com/easyeda/easyeda-eprj3-format)

第三方说明见 docs/third-party.md、web/NOTICE.txt 和 LICENSE。
