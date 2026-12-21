# Muse · S9.7 四层和六层 I²C 扩展板复核

只验本包，release=false。使用 Mock 本地模式和嘉立创 EDA 专业版网页，不调用 DeepSeek，不登录 GitHub，不测试实物、不下单，不打开或改动历史工程。先完成 A 才能做 B。

## A 离线

解压到新的短路径，进入含 run.py 的 Muse_S97 目录。建议 Python 3.12、Node.js 24、Python Playwright 与 Chromium。若需指定浏览器，请将 CHROME_PATH 设为可运行的绝对路径。先建 results 文件夹存日志，不预建其子目录。逐条执行，保存完整输出及实际退出码。任一命令非零先停，保留失败日志，不覆盖重跑；仅环境问题可换全新目录重跑离线部分。

```sh
python -B run.py verify
python -B run.py offline
python -B run.py catalog
python -B run.py smoke
```

- verify 清单 MATCH。offline 共 65 项 OK。catalog 先显示仅改文字的 BUS4、BUS6 仍 BLOCKED，再显示布局副本 88.6、87.1，最终 CATALOG_MATCH，12 个规格仅几何达标。
- smoke 自动启动本机回环服务。期望 OFFLINE_UI_MATCH 10+2、OFFLINE_DOWNLOADS_MATCH 7、两项 LAYOUT_UI_MATCH、QUALITY_EXPORTS_MATCH、LAYOUT_EXPORTS_MATCH、EDIT_UI_MATCH、EDIT_DOWNLOADS_MATCH 8。需核对 results/layout 的两组 1366 和 390 截图、评分 JSON 和布局副本，原件仍拦截，副本几何达标。results/quality 的 BUS4 文字副本为预期低分反例。
- 本轮只允许导入 **results/import97** 内的两个 CP97 文件。不要导入 layout、mock、quality、edit 中的工程。每次独立运行文件名带随机后缀，以本次 review.json 为准。

## B 嘉立创 EDA 专业版网页

先 BUS4，再 BUS6，各隔离导入一次。两板均为 48 × 32 mm、12 件、49 焊盘、9 网、12 个通道。板框、接口和所有器件型号不变。C1 与 J1 同行、与 U2 同列。标题移开 J1。地孔均为 16 个，含随 C1 移动的一个地孔。两板均保留 U2、C2 各自的 VCC 孔。

| 组别 | 导入文件前缀 | 线段 / 过孔 | 共享 VCC 孔 | 重铺铜区 |
|---|---|---|---|---|
| BUS4 | CP97_BUS4_ | 113 / 33 | U3 与 C3、U4 与 C4 各共用一孔 | 1、2、15 GND，16 VCC |
| BUS6 | CP97_BUS6_ | 107 / 38 | 只允许 U3 与 C3 共用一孔，U4 与 C4 保留独立孔 | 1、2、15、18 GND，17 VCC |

每组文件放入已建好的 results/eda/BUS4 或 results/eda/BUS6。禁止手修、同步变更、改规则或改层、覆盖同名工程、重复导入。遇到同名、导入警告、漂移、目检失败、飞线、DRC 异常就停该组，保留现场并说明原因。共同异常暂停下一组。未执行写 NOT_RUN，未知留 null。不得为了补图重复操作工程。

1. 导入后、重铺前导出 before.epro2。保存系统截图 schematic.png 和 pcb.png，检查 J1、标题、C1 对齐、丝印、焊盘和板边。用系统截图留一张独立的 vcc.png，放大 U3、U4 和对应电容区域，能辨认 VCC 孔及两段连接。可加局部图。避免在画布拖框或移动对象。
2. 按上表重铺全部原有铜区，不改网络和参数。做完整 DRC，留 drc1.pdf。保存并实际关闭原理图、PCB 两个标签，重开后再次完整 DRC，留 drc2.pdf。两轮均须 126 项、错误 0、飞线 0。若报告不显示飞线数，另存 rats1.png 和 rats2.png。保留重开后的 after.epro2、schematic.enet、pcb.enet。
3. 如实填写对应 review.json 中的 null，不改工程标识。saved、closedBoth、reopened、noManualEdits、textClear、silkClear、c1Aligned、vccChecked、allZonesRepoured 分别为已保存、已关双标签、已重开、没有手改、文字清晰、丝印清晰、C1 对齐、VCC 连接符合表格、已重铺全部铜区。使用布尔值。first 和 second 中 items、errors、ratsnest 用实际整数。notes.md 记录版本、文件名、两轮时间和关开过程、视觉与异常，勿写账号和私人路径。
4. 每组证据齐全后执行该组命令，留输出及退出码。

```sh
python -B run.py native BUS4
python -B run.py native BUS6
```

成功为 RECORDS_MATCH_PENDING_VISUAL_REVIEW，仍须独立人工复核。即使本轮阻断也要回传实际已生成的文件，保留失败日志，不补造。把整个 results 目录打成 Muse_return_S97.zip 并核实落盘，报告字节、文件数、SHA-256 及缺项，仅交项目负责人。无需另传账号、密钥、代理信息或操作环境。
