# CostPilot AI 联合收尾 · 1.6.0-preview.4+review.2

先读 Joint.html，报价空表见 Summary.html。Windows 工作台入口为 CostPilot/Start.cmd。旧版本请保留在独立目录。仅用于低速双层板评审，不可直接投板或采购。

## 一次交给 Muse

1. 将全新包解压到独立短路径，使用 Python 3.11+ 和 ngspice。将 ngspice_con 或 ngspice 放在 PATH 中，或用 NGSPICE_BIN 指向可执行文件。请先使用没有任何新增材料的原包。
2. 双击 06_Offline.cmd 或执行 `python -I -S -B -X utf8 batch_review.py`。命令核验清单，在临时副本上跑采购、传感器、旧版走线拒绝、客户资料预检、双路开关、分压改错以及新版混合板。输出在解压目录旁的 CostPilot-Check-*。空表检查返回 2 符合预期，外层批处理应返回 0。只回传 Muse_return_Offline.zip。运行前请不要把日志写进解压目录。
3. 请另由独立测试环境完成新版全量网表回归 `python -I -S -B -X utf8 test_custom.py CostPilot -v`，保留日志。已有交付与模块测试可用包内 test_delivery.py 和 test_modules.py。旧版本的 CI 和原生结论不沿用。
4. 原生仅针对 Mixed/CP_GEN_E19B720DB6F3.epro2。不要导入旧版 B82F396BD718，不改现有 AHT20-F 询价 RC 板。旧版混合板底部有走线和 SCL 过孔，修正后改用新指纹，不能继续使用旧报价或旧原图。
5. 在嘉立创的独立工程中导入，记录导入警告数、编辑器版本和实际检查时间。原理图运行 ERC。PCB 双面重铺后核对 U1 下方覆铜，运行完整 DRC。保存，关闭两个标签，重新打开两张图，再检查飞线和完整 DRC。保留完整工程名、计数、时间及检查范围。不要裁掉结果面板。若实际出现覆铜或规则变化，请保留原件并登记差异，勿为了匹配而改图。
6. 证据放在 Native，按下表命名。填写 record.json 的空字段，时间格式 YYYY-MM-DD HH:MM:SS。计数请填实测整数。使用 05_Native.cmd 或 `python -I -S -B -X utf8 finish_review.py --native`。若文件完整，核对 28 个位号、76 个焊盘、原理图和 PCB 回存，输出 Joint-*/NativeReview.zip 及摘要。该包仅供人工审图。原图应保留原始质量。若超出平台传输限制可分别回传各文件。缺图时只报告缺项。不得伪造或重复使用截图。

| 文件 | 内容 |
|---|---|
| erc.png | 原理图 ERC 结果 |
| first.png | 关闭前第一轮 DRC |
| closed.png | 保存后两标签均关闭 |
| reopened.png | 重开同一工程两标签 |
| second.png | 重开后第二轮 DRC，时间晚于第一轮 |
| nets.png | 飞线总数和工程名可读 |
| after.enet、after.epro2 | 新版原生网表和保存后工程 |
| record.json | 实测值、时间、编辑器与复验人，保留预填版本和摘要 |

本包按两轮范围一致且不少于已知 126 个检查项复核。版本或格式差异需人工复核。原图每张上限 8 MB，全套原生材料上限 20 MB。自动验证文件结构、摘要、重复截图、时间与网表，不自动识别截图内容或授予发布资格。

## 正式资料请用另一份离线副本

- 采购回件、原厂手册与台账说明见 SOURCING.md。使用 02_Review.cmd 或 04_Joint.cmd。真实材料仅保留在工作副本，不进入空表复测、Git 或公开回传包。
- 客户资料预检可在 Customer 中放 project.csv 或 project.enet，二选一。填写 request.json 的 width、height（毫米整数）、qty 和 change。CSV 表头为 ref,value,package,pins,x,y,angle。须包含一项明确修改，例如“把 R1 从 10k 改成 4.7k”。仅支持已识别的封装及数字脚号。未知引脚或封装需人工标定。已知示例只按有限签名排重，资料独立性仍须人工确认。
- 04_Joint.cmd 或 `python -I -S -B -X utf8 finish_review.py` 会分别汇总原生、采购与台账、客户预检、动态仿真和混合板，输出到 Joint-*/summary.json。某项阻断时继续检查其他项。退出 1 表示异常，退出 2 表示仍有待验收项目。不会启动客户总验收、推送、合并或发布。
- 前置功能真正验收后，客户总验收需记录原始资料、首次生成和核价、自然语言改参、更新后双图读回、再次核价、原生复核和客户确认。最终 CI 在同一提交通过后再合并，按同一版本定稿演示片并发布。目前旧演示视频的走线与新版不同，不应用作正式成片。

## 范围说明

奥松 AHT20 产品手册 A5 第 2 页给出 t63，第 5 页建议传感器底部避免走线或覆铜。本版仅对网表画板的 AHT20 路径增加双层走线与过孔限制，读回时检查顶层焊盘向外引出。温室板固定模板和 AHT20-F 询价路径未重画，不作相同保证。

动态检查使用一阶热响应和湿度响应，等效 RC 的 1 F 为归一化状态变量，不代表实际传感器内部电容。10 个 ngspice 测点的误差阈值 0.002 是软件交叉检查容差，不是器件精度。芯片内部实现、热耦合、迟滞和长期漂移均未获验证。参考手册 https://www.aosong.com/userfiles/files/media/AHT20%E4%BA%A7%E5%93%81%E8%A7%84%E6%A0%BC%E4%B9%A6%28%E4%B8%AD%E6%96%87%E7%89%88%29%20A5.pdf
