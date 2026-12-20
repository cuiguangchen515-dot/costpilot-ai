# Muse · CostPilot S9.5 工程理解和修改验收

本次只使用离线工作台和嘉立创 EDA 专业版网页，release=false。不需要 Key、DeepSeek、GitHub、实物或下单。不要改历史工程。短路径全新解压，进入含 run.py 的目录。旧版 S9 结果不要拷入。

## A 本地测试

建议 Python 3.12、Node.js 24、Python Playwright 和 Chromium。可通过 CHROME_PATH 指向已有可用的 Chromium 可执行文件。先核对这些环境，再开始。先建 results 目录放日志，勿预建 mock、edit、ready。按顺序执行并记录每条命令的退出码与完整输出。遇失败保留原件并停止相应步骤，不覆盖、补跑或手改结果。

```sh
python -B run.py verify
python -B run.py offline
python -B run.py smoke
```

smoke 在同一进程环境自启临时回环服务，自动跑旧版 10 题与双屏宽回归、复算下载，以及本轮两组编辑与回滚测试。不要再单独运行 browser、edit-browser 或 edit-review。预期 38 项离线测试通过，OFFLINE_UI_MATCH 10+2、OFFLINE_DOWNLOADS_MATCH 7 个工程、EDIT_UI_MATCH 和 EDIT_DOWNLOADS_MATCH 8 份快照。核对 results/edit 的 8 个 JSON、8 个工程和两张截图。RC 连改两次后分别撤销，LED 改一次再撤销，恢复时要求原件字节完全相等。失败项附上环境和错误行，不能用手填数据代替下载。

## B 嘉立创网页

仅在 A 全通过后，按 RC、LED 顺序，分别隔离导入 results/ready 里两个文件各一次。文件名随机，以 CP95_RC_ 和 CP95_LED_ 开头。勿导入 edit 里的 8 个快照。新建 results/eda/RC 和 results/eda/LED 存回传，以下操作两组相同。

| 工程 | 现场核对 |
|---|---|
| RC | 4 件、8 焊盘、3 网、4 通道。R1 为 68k、0603WAF6802T5E、C23231。C1 为 10n、0603B103K500NT、C57112 |
| LED | 3 件、6 焊盘、3 网、3 通道。R1 为 10k、RC0603FR-0710KP、C859094。电流估算已降为 0.13 mA，检查变更传播，不判定亮度 |

1. 导入后立即导出 before.epro2。核对原理图和 PCB 位号、标称值、可见型号与料号，检查丝印和原理图文字有无遮挡。用系统截图或打印 PDF 保存属性页，避免在画布拖选。
2. 重铺顶底 GND 后全项 DRC，须 126 项全 0、飞线 0。保留 drc1.pdf，飞线数未入镜时另存截图。
3. 保存，实际关闭原理图与 PCB 两个标签，重开工程再全项 DRC，标准相同。保留 drc2.pdf。导出 after.epro2、原理图 schematic.enet、PCB pcb.enet。两份 PDF 需为原始页面证据。
4. 每组 notes.md 记录网页版本、原始导入文件名、属性及文字检查结果、是否保存关双标签后重开、两轮时间及飞线数，记录所有异常。每组文件齐后分别运行对应命令，保存日志。

```sh
python -B run.py native RC
python -B run.py native LED
```

成功只表示 NATIVE_RECORDS_MATCH_PENDING_MANUAL_DRC。程序核对工程、填充、网表和 PDF 文件存在性，DRC 数字及操作过程另由人工复核。若出现同名、异常警告、值回退、任何 DRC 错误、飞线或比对失败，停止该组并保留现场，不同步、不手修、不调规则、不重导。遇相同机制可能影响另一组时也暂停，未做记 NOT_RUN。

## 回传

仅压缩 results 为 Muse_return_S95.zip，包含全部日志、notes 和已有原件，列出文件数、字节数、SHA-256 与未完成项。无须传源码、账号、用户目录或任何密钥。只回传项目负责人。
