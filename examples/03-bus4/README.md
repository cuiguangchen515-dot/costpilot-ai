# 四层 I2C 参考组合

安装 Python 3.12 和 Node.js 24，确保 python 与 node 均可从命令行调用。无需其他依赖、联网或 API 密钥。进入仓库根目录执行下列命令，或在本目录执行 python run.py。

```sh
python -X utf8 examples/03-bus4/run.py
```

输入为 做一块四层 I2C 扩展板，LM75B 温度传感器、24LC32A 存储和 PCA9536 扩展，供电 3.3 V，48×32 mm。

预期为 `GENERATED`，进程退出 0，release=false。核对 LM75B、24LC32A、PCA9536 组合的固定规格与 12 个器件、49 个焊盘、9 个网络。

每次在仓库 outputs 目录新建独立子目录，保存 result.json 和 .epro2 评审工程。只验证本地工具行为，原生 DRC 另行验收。
