# S69 R1 · Muse 单项复验

只查同一页面、同一套数、同一文件重开后会不会沿用旧报价。无需生成新板、打开嘉立创、登录、联网或重验前 14 张截图。release=false。

全新目录解压，用 Python 3.11+。新建 return 目录。请关闭旧服务或使用下列新端口。

```
python -I -S -B run.py test > return/test.log 2>&1
python -I -S -B run.py serve 8769
```

打开 http://127.0.0.1:8769/ ，页眉应有 S69 R1。请全程使用同一个标签页，不刷新、不切页、不改 100 套。通过界面选择文件，等待每次回读结束。若失败请留存当时画面和实际日志。

1. 「布局布线」点「重开 CP66」，选包内 examples/CP66_MCU_4L.epro2。点「核对品牌与用料」，选择富捷与芯声组合 32.9500 USD。保存 before。
2. 再次点「重开 CP66」，选刚才同一路径的文件。应恢复「核对品牌与用料」，不显示旧金额、旧选择或「导出核价报告」。保存 cleared。无需点击恢复公开价。
3. 展开「导入同条件报价 CSV」，导入 examples/DEMO.csv。应显示模拟 38.5200 CNY。保存 demo。第三次重开同一份工程。再次确认旧报价和报告导出均消失，保存 cleared_demo。
4. 点「核对品牌与用料」，应为原方案 33.6600 USD，保存 final。保持选中原方案，导出布局工程、核价报告和复核 BOM，依次改名 return/board.epro2、return/report.json、return/review.csv。执行下列复算。

```
python -I -S -B scripts/stage9/check69.py return/board.epro2 return/report.json return/review.csv > return/check.log 2>&1
```

预期 MATCH，工程摘要前缀 3b413fb2a857，REFERENCE，C23162_C2846678，金额 336600。请将五张核价区域截图、浏览器版本和操作记录放在 return，连同下载件、日志打包为 Muse_return_S69_R1.zip。只回传结果，截图较大时可分包。请明确记录有无刷新、超时或重试。
