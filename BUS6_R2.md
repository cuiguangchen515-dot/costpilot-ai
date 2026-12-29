# S9.9-R2 · BUS6 文档源码与原生 DRC 分项复核

解压到新的可写目录。保持原 CP98_BUS6 工程的二维 PCB 标签激活。双击 Start.cmd 一次，运行期间不要切换标签或编辑。无需重导、重铺或保存。将新生成的 Return_S99_R2_BUS6_*.zip 回传即可。即使 BLOCKED 也请保留该次回传，不需重复运行。

R1 回传中 38 个过孔网络、X、Y 全部匹配，参照孔径与外径为 20.47244 和 33.85827 mil，现场图元接口均为 20.4 和 33.8 mil。R2 用 getDocumentSource 读取当前 PCB 文档的 VIA 记录，复核归属，按网络、坐标和尺寸与参照及现场图元分别比较。只读不写，原始源码留在客户端内。回传仅含各项统计与结果，不包含网络名、原始坐标、账号、路径、会话或源码。

- source.state 为 BOUND 才能将源码结果关联到当前 PCB。matchesReference 和 matchesAPI 分别表示源码过孔记录与参照、现场图元读数是否相同。这里只检查内存中的文档源码，未核实磁盘文件夹或制造输出。
- 只允许完全一致或精确复现 R1 所测尺寸组合且其他核对字段一致的样本进入独立 DRC。发现新的现场差异、已绑定的源码出现其他尺寸或网络组合时停止。源码接口不可用时保留未确认状态，DRC 可独立运行。
- nativeDRC 为 PASS 要求布尔检查通过、详细分组数为零，且复核数据稳定。组数不等于检查项数量。图元严格比对为 DIFF 时，即使 DRC 通过，仍保留 BLOCKED。release=false。

官方接口说明见 https://prodocs.lceda.cn/cn/api/reference/pro-api.sys_filemanager.getdocumentsource.html 和 https://prodocs.lceda.cn/cn/api/reference/pro-api.pcb_drc.check.html 。
