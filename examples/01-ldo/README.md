# 追问电流后生成 LDO

安装 Python 3.12 和 Node.js 24，确保 python 与 node 均可从命令行调用。无需其他依赖、联网或 API 密钥。进入仓库根目录执行下列命令，或在本目录执行 python run.py。

```sh
python -X utf8 examples/01-ldo/run.py
```

输入为 LDO，3.3 V 转 1.8 V，板子 32×20 mm，电流还没定。 → 30mA

预期为 `NEEDS_INPUT → GENERATED`，进程退出 0，release=false。第一轮只追问电流。第二轮核对 30 mA 的原文位置及 5 个器件、12 个焊盘、3 个网络、5 个通道。

每次在仓库 outputs 目录新建独立子目录，保存 result.json 和 .epro2 评审工程。只验证本地工具行为，原生 DRC 另行验收。
