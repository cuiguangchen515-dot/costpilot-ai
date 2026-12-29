CostPilot AI 1.0 RC1 ｜ S81 本地补验
工作台两张全图已验。只做 Windows 和嘉立创，可分机。请不要把此包再次交给仅有 Linux、无嘉立创的环境。

一、准备
完整解压外包至一个新目录，保留内层 ZIP。需要 Python 3.11+，无需 pip 和 API Key。
双击 01_Prepare.cmd，看到 RC1 EXPORT CHECK MATCH 后继续。此步骤只解压并离线复算，不会启动应用。遇到错误请保留画面，不改原件。
非 Windows 环境若只做嘉立创，可在外包根目录执行 python3 -I -B -S -X utf8 local81.py prepare 和最后的 collect。

二、Windows 10/11 干净用户环境
在资源管理器中双击 CostPilot 下的 Start.cmd。记录是否自动打开本机页面，看到 V1.0 RC1、指南和五个页签。保存启动窗口与页面同屏照片 launch.png。
在启动窗口 Ctrl+C，旧地址禁用缓存刷新，应不再服务，保存 stopped.png。再次双击启动，新页面可用，保存 restart.png。
画面都放到 shots 目录。请在 notes.txt 记录异常，不能用命令行检查替代双击。

三、嘉立创 EDA 专业版
只导入 exports 下的 led.epro2，使用空白隔离工作区，遇到同名切换空间，不覆盖、不下单。记下版本、时间和工程名 CP63_MCU_LED。
输入 SHA-256 应为 7d4ded971235972f11316fb54240dad5daeb0919f242cc8d9bbc1b26b17614e5
1. 核对 U1.3 PA2、LED_IO、R3、D1、标注与丝印，特别留意 U1 位号。拍原理图、PCB 和原理图规则检查，分别存为 schematic.png、pcb.png、schematic_drc.png。
2. 从原理图和 PCB 分别导出 ENET 到 native 目录，文件名为 schematic.enet 和 pcb.enet。
3. 重铺顶底两面 GND，执行第一次完整 PCB DRC，记录统计与飞线，存 drc1.png。保存工程，关闭原理图和 PCB 两个标签，拍 closed.png。
4. 从同一工程重开原理图与 PCB，拍 reopened.png。再次运行完整 DRC，记录统计与飞线，拍 drc_after.png。重开后导出工程至 native 目录，命名 after.epro2。未展示的计数填 UNKNOWN。
所有截图放 shots 目录。可用同名 jpg、jpeg、pdf。如需补多张，把同一步的画面合为同名 PDF。检查后遮盖账号、私人路径等个人信息。

四、回传
填好 notes.txt。双击 02_Collect.cmd，等待生成 S81_local_日期时间.zip，复查包内文件再发回。可只交其中一项。未做的项目写 NOT_RUN。再次运行会另存新包。
脚本只收集上面指定名称的文件、notes.txt、状态和日志。其他文件不入包。全程本地处理，无自动上传。原生结构通过仍需核验截图，旧样例不能代替新检查。release=false。
