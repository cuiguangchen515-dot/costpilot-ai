# 从仓库重建 Windows RC1

本分支基于 S60 的 444b395，包含 S61–S81 的 23 个原始提交，当前补充提交修复源码仓库的打包缺项。候选应用版本为 1.0.0-rc.1。无需下载早期送验包或提供 Muse 原始回传。

## 从干净的克隆开始

在仓库根目录执行以下命令。使用 Git、Python 3.11+、近期 Node.js 和 npm。构建验证环境为 Python 3.12.8 与 Node.js 24.12.0。第一次安装锁定的前端依赖需要可访问的 npm 源或已有缓存。运行已生成的候选包只需 Python。

```
npm --prefix frontend ci --no-audit --no-fund
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
node product/rc1/ui81.cjs
mkdir out
python -I -S -B product/rc1/kit.py rebuild out
python -I -S -B product/rc1/test_install.py out/CostPilot_AI_v1.0_RC1_Windows.zip
python -I -S -B -m zipfile -e out/CostPilot_AI_v1.0_RC1_Windows.zip out
python -I -S -B -X utf8 out/CostPilot/start.py --check
```

请使用新的输出目录。重复构建时将命令中的 out 换成另一个空目录。遇到错误先检查该步骤，不要重新生成校验清单。Windows 上双击 `out/CostPilot/Start.cmd` 打开工作台。仓库根目录保留历史 BUS6 启动方式，product/rc1 下的启动文件供打包时使用。

## 可复核内容

- React 源码位于 frontend/src/studio，构建的 web 目录由 Git 忽略。使用项目自带的 build-studio.cjs 生成四个静态文件。旧版 Vite 应用与 RC1 的打包入口不同。
- product/rc1/inputs 内含两个离线模式标记、LED 与四层板样例，以及 LED 核价报告。打包器仅读取清单指定的文件，不改变日常开发服务配置。项目已有 80 个文件可原样复用。打包时对 Windows 启动文件和说明还原 CRLF 换行。
- product/rc1/installed-SHA256SUMS 对 93 个文件逐项校验，加上清单共 94 件。原始候选 ZIP 的 SHA-256 为 `bf1f2cfee6bcd9453837b2a554850ede7263e8a0c0556ee12952d6d68873a31f`。压缩库差异可能改变外层字节，若出现差异请记录环境和逐文件核对结果。
- 完整性测试会拒绝 7 类损坏或混放。自检应输出 RC1 SELF-CHECK MATCH，不会监听端口或执行嘉立创 DRC。VERSION.json 的 nativeDRC 记录打包时状态。[S81 收尾记录](S81_CLOSEOUT.md)列出后续复核和证据限制。
- 本候选固定离线，无需模型密钥。价格为参考快照，整板报价不完整。没有发布 Release，保留 release=false。
