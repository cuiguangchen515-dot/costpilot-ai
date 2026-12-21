# 目标验收表

2026-12-21 · S9.8 增量 · release=false

“本轮”指本地公开迁移测试。历史记录只说明所列样本，原始操作记录留在私人档案中。未附私有档案的项目无法由公开仓库独立复核。

| 目标 | 检验与通过条件 | 本轮结果 | 范围或缺口 |
| --- | --- | --- | --- |
| S9.8 桌面读取 | 文件夹索引、图页、PCB 和活动对象 | BUS6 实机 CLI 摘要通过 | [实测边界](S98.md)，历史副本仅有原理图，三组 PCB 离线合成 |
| S9.7 布局副本 | 12 个规格离线评分、两种 BUS 副本重建 | 两组网页样本 PASS | [局部修改与边界](S97.md) |
| S9.6 文字副本 | LED、NODE6 | 样本 PASS | 仅两组，已核对两轮 DRC 和画面 |
| S9.5 改件 | RC、LED | 样本 PASS | 改件、撤销、重开及双轮 DRC |
| S9 对话设计 | 双端十题、两种宽度追问、参数回读、下载和价格边界 | 离线 PASS | [测试方法与结果](S9.md)，人工独立验收待补 |
| 公开案例 | 根目录 python -X utf8 examples/run.py，五个目录均退出 0 | 5/5 PASS | 离线 Mock，3 份原生工程 |
| AI 需求处理 | 进入 brain 运行 python -B -m unittest discover -s tests | 82/82 PASS | 原文证据、调用顺序、有限重试和报价 |
| 十题验收 | 按 brain/README.md 执行 acceptance | 10/10 PASS | 5 个生成、3 个追问、2 个拒绝，未实跑本轮模型 |
| 后端回归 | 安装 backend/requirements.txt，另安装 gerbv 并加入 PATH，在 backend 运行 python -m pytest | 507 PASS | 含前期归档裁剪字段的复算，未执行旧版现场操作 |
| 工作台 | 在 frontend 运行 npm run build，检查 1280 和 390 像素宽度、6 族三档、JSON 和 CSV | PASS | 使用已有依赖，离线 npm ci 缓存不全。打包有大文件提示 |
| 保护规则 | 在根目录运行 python -B -m unittest discover -s scripts/readiness -p test_policy.py | 3 PASS | 原型，保护删除必须阻断并解释。未完成整板安全评定 |
| DeepSeek | 真实模型十题，参数、追问和拒绝均正确 | 本轮 NOT_RUN | 历史 deepseek-flash 首轮网络失败，第二轮 10/10、12 次调用。没有公开原始请求或账单 |
| 原生 EDA | 每个新工程隔离导入、重铺、126 项全检、保存关闭双标签、重开再检，两轮错误与未连接均为零 | 本轮 NOT_RUN | 早期 3V3、1V8、555 特定样本有双轮通过记录，不外推 |
| KiCad 直导 | 图板各 5/5 原生通道且网络与 DRC 均达标 | BLOCKED | S8.14 U/V/N 均 0/5，DRC 未运行 |
| 桌面端 | 用授权 CLI 读取隔离 .eprj3 真实对象并驱动验收 | NOT_RUN | [BUS6 只读摘要](S98-review.md)已核，真实文件夹联合比对及自动 DRC 未执行 |
| 自动美观 | 丝印、对齐、线长、过孔均来自真实几何或渲染，校准后达到阈值且 DRC 通过 | REVIEW | 已集成，85 分为项目阈值，尚未做通用校准。缺数据不可放行 |
| 同约束优化 | 功能、机械边界、层数、保护及评价口径等价，并且费用完整 | 未达成 | 不允许输出最省方案 |
| 公开参赛材料 | 项目资格与历史、仓库、公开案例、实操视频齐全 | 未完成 | 公开仓库已核，报名核验、原始历史和视频仍待补 |

本轮复核环境使用 Python 3.12、Node.js 24 和 Linux。成本页浏览器复验可在 frontend 构建后运行 `npm run preview -- --host 127.0.0.1 --port 4198`，另一个终端安装 Python Playwright 和 Chromium 后，在根目录运行 `python scripts/readiness/test_cost_ui.py`。可用 CHROME_PATH 指定已安装的 Chromium。

固定设计不能证明任意组合可用。S9 已通过本地离线回归，真实 DeepSeek 页面调用和本轮 EDA 验收待补。下一项为真实桌面文件夹与活动 PCB 一致性。不得将视觉评分、报价或模型建议作为绕过安全拦截的理由。
