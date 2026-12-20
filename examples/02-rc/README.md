# RC 单位换算

安装 Python 3.12 和 Node.js 24，确保 python 与 node 均可从命令行调用。无需其他依赖、联网或 API 密钥。进入仓库根目录执行下列命令，或在本目录执行 python run.py。

```sh
python -X utf8 examples/02-rc/run.py
```

输入为 做一阶 RC 低通，截止频率 1.06 kHz，尺寸 27 x 16 mm。

预期为 `GENERATED`，进程退出 0，release=false。将 1.06 kHz 归一为 1060 Hz，检查 4 个器件与 8 个焊盘。

每次在仓库 outputs 目录新建独立子目录，保存 result.json 和 .epro2 评审工程。只验证本地工具行为，原生 DRC 另行验收。
