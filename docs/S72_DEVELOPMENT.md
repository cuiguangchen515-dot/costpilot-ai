# S70–S72 · 开发说明

本地分支 develop/s70-72，基线 S69 收尾 c5b8875b91d41b1e693341f66414db95780e57d3。已做离线接口与 React 组件测试，等待 Muse 浏览器独立验收。没有调用真实 DeepSeek，没有新的嘉立创原生验收，未推送 GitHub。release=false。

## 使用边界

- S70 在布局布线、MCU 最小系统、有源信号板接入可选的 DeepSeek 复核。支持 CP66 双层与四层、CP63 ADC 与状态灯、CP60 两倍与三倍增益。支持明确的数量、相对切换和对前一预览的纠正，例如“请帮我生成200套四层板”“把双层板改成四层板”“不对，还是改回双层板”。采用有限中文语法。未识别的附加要求会拦截整轮。不能修改任意导入工程或自由增加新模块。
- 本地先校验句子、原工程和范围。联网模式再用 DeepSeek 工具调用交叉检查，仅传已识别本句、页面类型、当前方案与数量。模型仅能提议目标与套数，两者都必须与本地一致。每次显式授权最多请求一次，错误即停。确认、撤销、重做均不调用模型。不会上传 EPRO2、BOM、报价表、完整对话和凭据。确认记录保存结构化轮次，不存用户原文、上游响应或临时确认令牌。
- S71 缺少方案时先追问。最多 8 轮预览，单次确认凭据有效 15 分钟。服务最多保留 64 份临时草稿。修正会消费上一份凭据。过期、已确认、取消或用错工程及套数时拒绝。预览基于原生生成器和回读校验，确认前不替换当前项目。仅修改数量时复用原始工程字节。公开参考沿用 S69，CP60 不补猜价格。整板与采购节省均未核实。
- S72 复用各页独立的 12 个版本历史。成功应用可撤销、重做，撤销后提交新版本会截断原重做分支。版本切换时旧核价面板清空。进入多轮模式时以当前已确认版本的数量为准。切回快捷指令丢弃界面草稿。历史只保存在本次页面内，刷新前请导出工程和记录。
- 回传由 check72.py 对照指定本地输入顺序复算。先校验两个原生文件内容，再比对逐轮设计记录。跨环境 ZIP 外层压缩可能不同，单纯改套数的两份工程仍要求字节一致。examples 为离线开发样例，不代表 Muse 回传。

## 启动及恢复

直接试用请看 00_START.md。两个 ZIP 均只提供离线运行方式。完整 Git 历史需先恢复 S69 收尾提交。将 S72_delta.bundle 放到已有基线的仓库副本根目录，在未占用的本地分支恢复。

```
git bundle verify S72_delta.bundle
git fetch ./S72_delta.bundle refs/heads/develop/s70-72:refs/heads/review/s72-dev
git rev-parse review/s72-dev
```

在独立的开发副本中执行下列命令。使用 Python 3.11+、Node 24 和 frontend/package-lock.json 对应依赖。构建会更新 web 目录，请勿在验收原件上执行。重打包需原 S69 收尾 ZIP。

```
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
python -I -S -B scripts/stage9/accept72.py output/examples
node scripts/stage9/ui72.cjs output/examples/fixture72.json
python -I -S -B scripts/stage9/check72.py output/examples
python -I -S -B scripts/stage9/pack72.py ../CostPilot_S69_Closeout.zip output/CostPilot_S72_Muse.zip
```

## 可选真实模型检查

仅限已授权的完整源码环境。遵循 brain/PROVIDER_GUIDE.md，沿用项目固定模型 deepseek-flash 和受信连接。授权用户通过本地环境提供 DEEPSEEK_API_KEY、DEEPSEEK_MODEL、COSTPILOT_ALLOW_LIVE=1。不要把密钥放入脚本、浏览器、日志、压缩包或仓库。工作台逐轮勾选并预览，未勾选始终本地。另有独立命令 python -I -B -S scripts/stage9/live72.py --allow-paid-deepseek，用于已明确授权的三句固定测试，最多三次计费请求，任一失败即停。未配置或未授权时拒绝执行。离线测试的模拟通过不能替代真实联网结论。
