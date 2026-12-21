# Muse · S9.8 离线回归

仅做本包离线检查。用户本人另测桌面版。无需嘉立创网页登录、导入、CLI 客户端、模型 Key、GitHub 或实物。release=false。

1. 解压到全新可写短路径，进入含 run.py 的 Muse_S98 目录。使用 Python 3.12、Node.js 24、Python Playwright 与 Chromium。若需指定浏览器，用 CHROME_PATH 设置安装位置。可先建 results 放日志，不预建子目录。
2. 依次执行下列命令，逐条记录输出及退出码。任一命令非零则停止并保留日志，不改程序，不覆盖原始结果。环境问题需要换全新目录复测，保留首轮记录。命令运行结束前不要提前打包。

```sh
python -B run.py verify
python -B run.py offline
python -B run.py catalog
python -B run.py desktop
python -B run.py smoke
```

3. verify 清单 MATCH，offline 82 项通过，catalog 为 12 个规格几何达标。BUS4 和 BUS6 仅改文字仍 BLOCKED，布局副本 88.6、87.1 分。desktop 是三份离线合成文件夹回读，须见 DESKTOP_FIXTURES_MATCH 3 live=NOT_RUN nativeDRC=NOT_RUN。results/desktop 下有 RC、BUS4、BUS6 三份 CP98 参照工程。不可把它们或临时测试目录当成桌面客户端生成的 .eprj3。
4. smoke 启动回环工作台。需 OFFLINE_UI_MATCH 10+2、OFFLINE_DOWNLOADS_MATCH 7、BUS4 和 BUS6 各 LAYOUT_UI_MATCH、QUALITY_EXPORTS_MATCH、LAYOUT_EXPORTS_MATCH、EDIT_UI_MATCH 和 EDIT_DOWNLOADS_MATCH 8。确认 layout 两组双宽度截图、JSON 和副本实际落盘。既有回归会生成 import97 与空白复核单，仅用于比较，**不要导入、不要填写、不要执行 native**。
5. 记录版本、异常、实际退出码和未运行项到 results/notes.md。将整个 results 目录打成 Muse_return_S98.zip。核对文件数、字节数和 SHA-256，只交项目负责人。不得回传机器路径、会话、账号或密钥。
