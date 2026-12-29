# S69 开发备份与恢复

本地 develop/s67-69，从 S66 收尾 32d139f18bbd56c5b60dc55ab29e0850ba08f350 继续。Muse 独立验收待回传。仅支持 CostPilot 导出的 CP63 ADC/LED 与 CP66 双层/四层。运行方式见根目录 00_START.md。

## 核价口径

S67 按位号统计品牌发源地。具体品牌资料、规格页、缓存价格网址和最小订购量来源见 brain/catalog69.py 或 examples/report.json 的 parts 和 book.offers。大陆品牌比例不代表制造地、封装地或供应链国产化率。S68 对同料号先合并，再按起订量和订购倍数向上取整，按订购量取达到的最高数量档。金额存储为万分之一货币单位的整数。库存不足或缺项时方案总额留空。每种组合都与同一文件同一套数的原方案相减，负数代表参考价较低。报价与工程均有散列记录。

公开数据为 2026-12-28 查阅的 LCSC 美元页面缓存，使用可见常规价格，不进行实时更新。缓存时点不同，税况不明。报价导入使用 supply38 表头。UTF-8，库存等为整数，首档必须覆盖起订量。供应商、日期、条款、CNY、含税 true 保持一致。多阶梯逐行填写，按数量递增，物料、库存和凭证字段须一致。未报价的料号删行。程序仅检查凭证摘要格式及行间一致性。对账前需独立核实原件、有效期、运费、税费与交付条件。DEMO、PARTIAL、BAD_TAX 全部为模拟数据。不同日期或来源的材料不能形成真实降本结论。未取得齐套凭证，整板报价 INCOMPLETE，verifiedSavings=null。

S69 以同封装和关键规格匹配，仅枚举两种上拉备选与一种去耦备选及保留原件，共六个组合。R1/R2 一起替换，C1 独立选择。未验证替代型号的焊盘、降额、温漂或电容偏压曲线。禁止直接按候选投产。报告复算可检查自洽性，不能证明供货、测试执行人或凭证的真实性。

## 开发恢复

解压包自带工作台前端源码和构建锁文件、离线服务、验收脚本及样例。examples/report.json 与 review.csv 为 React 组件测试输出，非 Muse 回传。完整仓库增量恢复需已有上述 S66 提交。在副本中执行，使用未占用的分支名。

```
git bundle verify S69_delta.bundle
git fetch ./S69_delta.bundle refs/heads/develop/s67-69:refs/heads/review/s69-dev
git rev-parse review/s69-dev
```

以下在单独开发副本执行，重建会更新静态资源。测试使用 Node 24、已按 frontend/package-lock.json 安装的依赖及 Python 3.11+。未安装依赖时先执行 npm ci --prefix frontend。不要改动验收包。

```
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
python -I -S -B scripts/stage9/accept69.py output/examples
node scripts/stage9/ui69.cjs output/examples/fixture69.json output/examples
python -I -S -B scripts/stage9/check69.py output/examples/CP66_MCU_4L.epro2 output/examples/report.json output/examples/review.csv
python -I -S -B scripts/stage9/check69.py output/examples/CP66_MCU_4L.epro2 output/examples/demo.json output/examples/demo_review.csv output/examples/DEMO.csv
python -I -S -B scripts/stage9/pack69.py ../CostPilot_S66_Muse.zip output/CostPilot_S69_Muse.zip
```

打包依赖原始 S66 Muse 包，校验其固定散列。Git 增量不保存生成的 web 目录。使用空输出目录。GitHub 未推送，release=false。
