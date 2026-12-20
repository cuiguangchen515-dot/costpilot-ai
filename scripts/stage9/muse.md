# Muse · S9.6 可读性与文字修正验收

本轮只用离线工作台及嘉立创 EDA 专业版网页，release=false。无需 DeepSeek、GitHub、实物或下单。保留既有项目。所有输入仅来自本包。不要传递账号、密钥、代理信息或机器路径。

## A 离线与浏览器

在新的短路径目录解压，进入含 run.py 的 Muse_S96 目录。建议 Python 3.12、Node.js 24、Python Playwright 和 Chromium。先确认浏览器可启动。若需指定可执行文件，CHROME_PATH 用有效的绝对路径。可先建 results 放日志，不要预建子目录。逐条执行并保留完整输出和退出码。

```sh
python -B run.py verify
python -B run.py offline
python -B run.py catalog
python -B run.py smoke
```

- 完整性 MATCH，56 项离线测试通过。catalog 应输出 12 份规格的评分到 results/scores.json。原始 3 份达标，9 份有文字风险。使用独立修正副本后共 10 份达标。BUS4 84.2、BUS6 83.0 仍 BLOCKED，属于预期拦截。门槛 85 分。不得调低。
- smoke 自行启动回环服务。应有 OFFLINE_UI_MATCH 10+2、OFFLINE_DOWNLOADS_MATCH 7、QUALITY_EXPORTS_MATCH、EDIT_UI_MATCH、EDIT_DOWNLOADS_MATCH 8。检查 results/quality 的 RC、LED、BUS4、NODE6 双宽度截图、JSON 和 3 份副本，确认低分未误放行。暂不接受模型账单或旧版工程作替代。
- 未按预期时，记录对应环节并停止，保留已有原件。环境问题保留首轮日志，修好运行环境后仅在另一全新解压目录复测。不能修改程序、阈值或验收题。

## B 原生网页验证

仅当 A 全部符合预期时，导入 results/import96 下的两个文件，先 CP96_LED_，后 CP96_NODE_。不要导入其他目录的工程。各组各一次，隔离操作，禁止覆盖、同步变更、手调或重导。results/eda/LED 和 results/eda/NODE6 已由程序创建，分别放以下证据。不得改动 review.json 已填好的工程标识。

| 工程 | 预期与重点 |
|---|---|
| LED | 本轮用 S9 第 03 题原始 270 Ω 电阻，未套用 S9.5 的换阻值样本。3 件、6 焊盘、3 网。78.8 → 94.8。检查左右两个 ANODE 均未出框，同时查看 VIN、GND，文字不挡线。重铺两层 GND。 |
| NODE6 | 42 件、142 焊盘、35 网、六铜层。82.2 → 90.2。检查 C17 的 10n 已离开图纸右下标题栏，未压上方型号。按工程原始设置重铺全部铜区，顶底 GND、内层 15 与 18 的 GND 及 17 的 VCC 均须保留，不调整层或网络。 |

1. 导入后、重铺前导出 before.epro2。检查原理图目标文字以及实际 PCB 位号、焊盘、器件外形与板边。分别存系统截图 schematic.png、pcb.png，必须看清目标。若一张放不下，可追加局部图。用系统截图，避免在画布拖框移动走线。
2. 重铺后执行完整原生 DRC，保留 drc1.pdf。保存并实际关闭原理图和 PCB 两标签，重开后再运行完整 DRC，保留 drc2.pdf。两轮都需 126 项、错误 0、飞线 0。PDF 未显示飞线数时，各另存 rats1.png 和 rats2.png。导出重开后的 after.epro2、原理图 schematic.enet、PCB pcb.enet。
3. 如实填写各组 review.json 中的 null。saved、closedBoth、reopened、noManualEdits、textClear、silkClear 依次为保存、关闭双标签、重开、未手改、原理图文字清晰、PCB 丝印清晰。用 JSON 布尔值 true/false，未知留 null。first、second 分别是两轮实际检查项数 items、错误数 errors、飞线数 ratsnest，填整数。notes.md 写网页版本、文件名、两轮时间、目检结果和任何异常，不写账号。
4. 每组证据齐全后在包根目录运行对应命令并保留日志。

```sh
python -B run.py native LED
python -B run.py native NODE6
```

以最后一行和退出码为准。RECORDS_MATCH_PENDING_VISUAL_REVIEW 仍需 GPT 人工核对。不得凭程序输出跳过画面检查。异常警告、同名、DRC 错误、飞线、重开回退或视觉不符时停该组，不修图、不补造、不调规则，保留现场。若存在共同风险则暂停下一组。未做记 NOT_RUN。没有真实目检证据不能报通过。

## 回传

把整个 results 压成 Muse_return_S96.zip。含日志、评分、下载工程、截图、两组 EDA 原件、复核单和操作记录。检查确实落盘，报告字节数、文件数、SHA-256、通过项和阻断项。仅发项目负责人。
