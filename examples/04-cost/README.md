# 无价格表的三档估算

安装 Python 3.12 和 Node.js 24，确保 python 与 node 均可从命令行调用。无需其他依赖、联网或 API 密钥。进入仓库根目录执行下列命令，或在本目录执行 python run.py。

```sh
python -X utf8 examples/04-cost/run.py
```

输入为 LDO 输入3.3V 输出1.8V，30mA，32×20mm，3套

预期为 `QUOTE_INCOMPLETE`，进程退出 0，release=false。三档金额留空，分类为方案差异。禁止给出采购或优化结论。

每次在仓库 outputs 目录新建独立子目录，保存 result.json。只验证本地工具行为，原生 DRC 另行验收。
