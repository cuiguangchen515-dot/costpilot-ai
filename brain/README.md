# AI-01 命令行

当前基线见 [S10–S12 收尾](../docs/S12_CLOSEOUT.md)。早期网页入口见 [S9 对话设计](../docs/S9.md)。

从仓库根目录运行，离线需要 Python 3.12 和 Node.js 版本 22 以上，推荐本次测试的 Node.js 24。报价引擎已由项目内 TypeScript 代码生成，离线命令无需安装前端依赖。执行 `node brain/compile_quote.cjs` 可在安装前端依赖后重新编译。

```sh
python -X utf8 -B brain/main.py list_circuits
python -X utf8 -B brain/main.py ask "LDO 输入3.3V 输出1.8V，32×20mm，电流还没定" --followup "30mA" --action generate
python -X utf8 -B brain/main.py ask "LDO 输入3.3V 输出1.8V，30mA，32×20mm，3套" --action cost_tiers
```

- ask 使用离线 Mock，命令输出中的每一轮 status 决定结果。缺参只接受有明确依据的后续消息。原文位置、单位、语义方向及范围由程序核验。输入较复杂时可能保守拒绝。
- 工具清单由 list_circuits 返回。validate 先行，单次许可与会话、轮次和参数绑定。generate 只生成已支持的评审工程。多层仅支持固定模块组合。禁止把模板中参考数值当成用户参数。
- cost_tiers 支持 RC、LDO、TIMER、AMP、LED、MCU。缺价或未覆盖时为 QUOTE_INCOMPLETE，完整为 ESTIMATED。可用 --prices 指向仓库外 JSON，prices 以供应编号为键、两路单价字符串数组为值，可附 source 与 asOf。核算不含制板、装配或运输。
- 本地运行 `python -X utf8 -B brain/main.py acceptance` 可执行十题，输出到当前目录的 Muse_return_AI01 目录和同名 ZIP。为防覆盖，重复验收请在新临时目录使用脚本绝对路径，或使用根目录示例脚本。不要提交运行产物。
- 只有显式选择联网验收才调用真实模型，可能产生费用。详见 [Provider 文档](PROVIDER_GUIDE.md)。本测试批仅用 Mock。
