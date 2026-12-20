# 超出规格的需求

安装 Python 3.12 和 Node.js 24，确保 python 与 node 均可从命令行调用。无需其他依赖、联网或 API 密钥。进入仓库根目录执行下列命令，或在本目录执行 python run.py。

```sh
python -X utf8 examples/05-unsupported/run.py
```

输入为 要一个 LDO，输入 12V，输出 5V，负载 300mA，尺寸 32×20mm。

预期为 `UNSUPPORTED`，进程退出 0，release=false。拒绝超出当前 LDO 参考范围的请求。检查无工程产出。

每次在仓库 outputs 目录新建独立子目录，保存 result.json。只验证本地工具行为，原生 DRC 另行验收。
