# CostPilot AI · S49–S51 开发记录

2026-12-27　基线 083866f　分支 develop/s49-51　待 Muse 工作台与嘉立创验收　release=false

仓库未指定这三个阶段的固定规格。本轮接续 S48，从同功能比价推进到生成换料副本。S48 样例中的 B 版虽然只需 170 元，但有 5 个器件不满足原指令中的大陆品牌限制。保留 B 作为历史对照。新比较以合规的 C 版为起点。

## 本轮实现

- S49 重新核对当前 CP42 工程、S45 预算回执及 S48 完整记录。复用现有库，按相同功能、大陆品牌、原美元元件预算和不降低最小电阻额定电压筛选。只有一个合格备选时开放比较。没有候选或候选不唯一时停止，不承诺覆盖任意电路。
- S50 沿用 S48 的同供应商、同日、同批量、人民币含税条款。共用物料继承原报价。额外模板仅补新料和 D 版加工、物流等费用。分别检查美元元件快照与人民币整批上限，无汇率换算。两版超预算、未省钱、缺价、短库存、日期不同和旧预览都不能生成 D。
- S51 先预览再确认。按新料号生成独立的嘉立创原理图与 PCB 工程，保留 C 版。校验布局几何、图纸、接插件、网表、BOM、工程重开和预算差额。D 版的换料记录内含原 C 版工程、两轮报价和旧回执。重开 D 后可独立复算。散列用于一致性核对，无法认证供应商、报价或作者。

## 样例与边界

100 套，C 为 CP42_TVL_H_G，D 为 CP42_TVL_F_G。将 R11、R12、R21、R23 的 10 kΩ 电阻从 C115324 改为富捷 C2906982。仍为 14 个器件、28 个引脚和 8 个网络。按现有库的品牌归属为大陆品牌 14/14，生产地与采购渠道未核实。美元元件快照从 13.15 升至 13.71，仍在 14 美元内。

模拟报价中，D 元件多 2 元，贴装少 8 元，合计从 173 降至 167 元。整批上限 170 时还余 3 元。贴装降低仅为演示假设，实际换料没有已证实的节省。真实整板报价 INCOMPLETE，verifiedSavings=null，allowPurchase=false。D 版机械适配未核实，原生 DRC 待验，不继承 C 版结果。

## 用户报价

先在 C 版工作台中导入合规的 S48 USER 报价，完成整板核价。进入“同功能换料”导出备选模板。请沿用导出的 mode、baseTicket、file、boards、日期、币种、含税、供应商和条款。DEMO 模板只能用于演示。USER 没有模拟试算按钮。

- 仅补 offers 中新增料号，保留型号，填写库存 stockSnapshot、起订量 moq、包装倍数 multiple、从起订量开始逐级递增的 tiers 和报价凭证 evidenceSHA256。缺单价可移除该料号条目。
- amounts 按整批填写 pcb、assembly、shipping、other。以万分之一元为整数单位，30 元填 300000。未知填 null，确认免费才填 0。顶层 evidenceSHA256 填服务报价凭证散列。凭证散列用 64 位小写十六进制。
- 在页面按元填写整批上限，最多四位小数。导入补充报价，检查差额后确认。S51 记录包含原工程及报价，分享前请检查敏感信息。

## 本地验证

TypeScript 严格检查、工作台生产构建、S48 和 S51 React 组件模拟操作均通过。送验包解压后验证了 103 个文件和 S46–S51 六组离线测试。USER 路径使用合成数据。用本地生成的副本和记录验证了回传检查器。真实浏览器操作与原生双轮 DRC 尚待 Muse。送验包 SHA-256 为 c52cc3ad9ce584d80bb57a11548c5b3bae5385de68bf45feaa16737882da9659。

开发包内 examples/ 为本地示例。送验请使用单独的 Muse 包，按 00_START.md 从工作台下载工程。S51_delta.bundle 从 083866f 起，含本轮代码和测试，未推送远端。开发包内有工作台构建源码和锁文件。先在未改动的副本校验清单。前端测试需按 frontend/package-lock.json 安装依赖。生产构建会重写 web/。

```
python -I -B run.py test
python -I -B scripts/stage9/check51.py examples
python -I -B scripts/stage9/accept48.py cases test48
python -I -B scripts/stage9/accept51.py cases test51
node scripts/stage9/ui48.cjs test48
node scripts/stage9/ui51.cjs test51
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/build-studio.cjs
```
