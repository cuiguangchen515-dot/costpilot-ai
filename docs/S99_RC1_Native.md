# RC1 原生回传核对

Muse_return_RC1.zip 的 SHA-256 为 1cbb77b1d5d824717c0f2564ca0bf4bd0f9c2075e4db4bc9629b5ff3b66b89ae。仅收到一份离线记录及三份与 RC1 相同的 c51 文件。离线复跑 10/10。三组新原生证据均未到，release=false。

CostPilot_S99_RC1_Native_Muse.zip 的 SHA-256 为 b1fb68a05c0077fd6f57daa2f9ca0ac184240fa8a11c6b162795c971cb8d360c。脚本 scripts/stage9/check_rc1_native.py 作为该包的独立检查器，使用包内同目录的 cases.json 和 input。只匹配本次交付的三个 REVIEW 文件。重新生成的不同文件需要重新核对身份。解压，在 RC1_Native 内运行以下命令。最后一条使用可信 RC1 程序目录，路径按实际位置填写。

```text
python -X utf8 -B -I -S check_rc1_native.py --inputs
python -X utf8 -B -I -S check_rc1_native.py --kit ../CostPilot_RC1 --return-dir return
```

三组输入校验通过。空目录、错用旧 C5 工程、重复 DRC PDF 均能拦截。通过自动检查仍需人工核对两轮原始报告、重开记录和可读性。实际回传的正向验收待执行。
