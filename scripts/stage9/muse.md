# Muse · CostPilot S9 对话设计验收

从新目录解压，使用短路径，例如 S9。不要放到已有仓库。用 Python 3.12、Node.js 24 和桌面浏览器。从含 run.py 的目录操作。脚本只绑定 127.0.0.1，不需要 npm 安装。所有结果放入 results 子目录。工具不会自动上传。

先做 A、B。C 仅在用户已明确授权本轮付费测试且已从安全配置注入凭据时执行。D 只在 C 通过、嘉立创可用并确认使用隔离工程时执行。未执行项写 NOT_RUN。按首次实际结果记录，保留失败现场与下载文件，不手工修复、不改验收题、不以重试覆盖。不要使用真实客户资料、历史工程或个人账号截图。

## A · 完整性与离线

执行以下命令，保留退出码与控制台摘要。verify 应为 MATCH，offline 应为 32 项通过。serve 持续运行，显示 live=False。运行时不要改动包内文件。

```sh
python -B run.py verify
python -B run.py offline
python -B run.py serve
```

## B · 工作台

浏览器打开 http://127.0.0.1:8765/。检查能力清单共 9 族。保持 Mock 模式。可在第二个终端使用已装 Chromium 和 Python Playwright 的环境自动执行以下两条命令。可以用 CHROME_PATH 变量指定 Chromium 可执行文件。若无自动化环境，直接按下面的人工清单操作，二选一即可。

```sh
python -B run.py browser
python -B run.py review
```

人工操作时把文件放入 results/mock。每题点新对话，用 brain/demands.json 中的 text 原文发送。01 至 05 预期 VALID，核对参数和原话后点击生成并实际下载 .epro2，保留原名。06 至 08 追问且不能生成，09 和 10 拒绝且不能生成。每题导出记录，按题号改名为 01.json 至 10.json。不要修改文件内容。

再分别在宽度 1366 和 390 下执行以下流程，每次新对话。点 LDO 稳压板示例后发送，首次追问电流。只回复 30mA，确认参数原文是第二轮。填 3 套，不勾模拟，查看三档，应为 QUOTE_INCOMPLETE。导出记录命名 missing-1366.json 或 missing-390.json。勾选模拟单价后再次查看三档，预期 ESTIMATED 且仅为方案差异。确认生成工程、选择 VOUT 高亮、下载原名工程、导出记录命名 LDO-1366.json 或 LDO-390.json，截取页面保存 1366.png 或 390.png。发送“电流改为80mA”后应为 UNSUPPORTED，旧下载入口消失。人工清单完成后同样运行 review。

review 应为 OFFLINE_DOWNLOADS_MATCH，14 份记录、7 份工程和 2 份截图。只有 JSON 内记录工程名而没有文件时不能通过。核验重算不修改原件。若浏览器测试停止，把已有输出和错误行保留，不另造补件。

## C · 可选真实 DeepSeek

没有本轮授权或凭据时直接记 NOT_RUN，先回传离线结果。已授权时关闭离线服务，用本机安全配置向服务进程提供 DEEPSEEK_API_KEY、DEEPSEEK_MODEL（deepseek-flash）和 COSTPILOT_ALLOW_LIVE（1）。若使用已获授权的本机 HTTP CONNECT 出口，可另设 COSTPILOT_TUNNEL_PORT 为本机端口。其他代理环境变量不会自动生效。TLS 验证必须开启。不要传递凭据给页面，不记录环境变量、请求头、原始响应或代理地址。

```sh
python -B run.py serve --allow-paid-deepseek
```

确认 live=True，重新打开本机地址，选择 DeepSeek 并勾选本次联网确认。仅做一条两轮 LDO 任务，最多 6 次计费调用。用 LDO 示例发送，等待追问，只回复 30mA。若调用或校验未达预期，停止该项，导出失败记录，不切回 Mock 充当真实结果。正常时确认参数，输入 3 套，勾模拟单价，查看三档，生成工程，下载原名 .epro2，导出 live.json，保存页面截图。全部放到 results/live。执行以下命令。

```sh
python -B run.py review-live
```

应为 LIVE_RECORDS_MATCH_PENDING_DRC。该命令仅能验证记录与生成物的一致性，不能认证模型调用身份。请在 notes 中记录实际模型、调用结果和是否经授权代理，不写密钥和代理详情。

## D · 嘉立创网页端复核

仅使用 C 本轮新生成的一份 LDO，隔离导入一次。同名或警告异常先停。检查 5 件、12 焊盘、3 网、5 个原生通道，重铺双面 GND，执行完整 DRC。保存并关闭原理图和 PCB 两个标签，重开后再 DRC。两轮须各 126 项全 0、飞线 0。不得导入变更、手工修改、调低规则或覆盖旧工程。把 before.epro2、after.epro2、原理图及 PCB 的两份 .enet、两轮 DRC 证据和操作记录放入 results/eda，和 C 的原始下载分开。遇阻保留现场，未验证部分标为 NOT_RUN。

## 回传

将 results 目录单独压缩为 Muse_return_S9.zip，含各步日志摘要、notes.md、原始 JSON、工程、页面截图和已取得的 EDA 证据。逐项核对是否实际落盘，记录包大小与 SHA-256。不包含源码、用户目录、浏览器配置或密钥。只向项目负责人交付。所有分支 release=false，实物测试不在本轮范围内。
