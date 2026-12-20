import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  createDesignTask,
  getDesignArtifact,
  getDesignFile,
  getDesignTask,
  getDesignTrace,
  listDesignTasks,
  modifyDesignTask,
  retryDesignTask,
  supplyDesignInputs,
} from '../services/api'
import type { DesignStage, DesignStatus, DesignSummary, DesignTask } from '../types'

const STAGE_LABELS: Record<string, string> = {
  REQUIREMENT: '需求解析',
  TOPOLOGY_PLAN: '拓扑规划',
  PARAMETER_CALC: '参数计算',
  COMPONENT_SELECTION: '器件选型',
  SPICE_SIMULATION: 'SPICE 仿真',
  OPTION_COMPARISON: '方案比较',
  EDA_BINDING: '真实器件绑定',
  SCHEMATIC_GENERATION: '原理图生成',
  NETLIST_VALIDATION: '网表与保存重开',
  MODIFICATION: '修改与复验',
}

const STATUS_LABELS: Record<string, string> = {
  CREATED: '已创建',
  RUNNING: '执行中',
  PASS: '通过',
  NEEDS_INPUT: '需要补充输入',
  UNSUPPORTED: '不支持',
  BLOCKED: '阻塞',
  VALIDATION_FAILED: '验证失败',
  EXECUTION_FAILED: '执行失败',
  FAILED: '失败',
  SKIPPED: '跳过',
  PENDING: '待执行',
}

const ARTIFACT_KINDS = [
  'requirement_ir',
  'topology_ir',
  'parameter_report',
  'selection_report',
  'spice_report',
  'comparison_report',
  'schematic_plan',
  'eda_manifest',
  'validation_report',
  'change_plan',
]

type Bag = Record<string, any>

function statusClass(status: DesignStatus | string): string {
  if (status === 'PASS') return 'badge badge--ok'
  if (status === 'RUNNING') return 'badge badge--run'
  if (status === 'NEEDS_INPUT') return 'badge badge--warn'
  if (status === 'BLOCKED' || status === 'UNSUPPORTED') return 'badge badge--block'
  if (status === 'SKIPPED' || status === 'PENDING') return 'badge badge--muted'
  return 'badge badge--error'
}

function errMsg(error: unknown): string {
  const candidate = error as Bag
  return (
    candidate?.response?.data?.detail ??
    candidate?.response?.data?.error?.message ??
    candidate?.message ??
    String(error)
  )
}

function fmt(value: unknown, digits = 2): string {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value.toFixed(digits)
  }
  return value == null ? '—' : String(value)
}

export function AIDesign() {
  const [params, setParams] = useSearchParams()
  const [requirement, setRequirement] = useState('RC低通滤波器，截止频率2kHz')
  const [sourceImpedance, setSourceImpedance] = useState('100')
  const [loadImpedance, setLoadImpedance] = useState('100000')
  const [designId, setDesignId] = useState<string | null>(params.get('design'))
  const [task, setTask] = useState<DesignTask | null>(null)
  const [artifacts, setArtifacts] = useState<Bag>({})
  const [trace, setTrace] = useState<Bag[]>([])
  const [recent, setRecent] = useState<DesignSummary[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [pollKey, setPollKey] = useState(0)
  const [showRawTrace, setShowRawTrace] = useState(false)
  const [evidence, setEvidence] = useState<{ path: string; content: Bag } | null>(null)
  const [modifyText, setModifyText] = useState('把 C1 换成 22nF')
  const timer = useRef<number | null>(null)

  const loadEvidence = useCallback(
    async (path: string) => {
      if (!designId) return
      try {
        const content = await getDesignFile<Bag>(designId, path)
        setEvidence({ path, content })
      } catch (e) {
        setError(errMsg(e))
      }
    },
    [designId],
  )

  const loadArtifacts = useCallback(async (id: string) => {
    const results = await Promise.allSettled(
      ARTIFACT_KINDS.map(async (kind) => [kind, await getDesignArtifact<Bag>(id, kind)] as const),
    )
    const bag: Bag = {}
    for (const result of results) {
      if (result.status === 'fulfilled') {
        bag[result.value[0]] = result.value[1]
      }
    }
    setArtifacts(bag)
    try {
      setTrace(await getDesignTrace(id))
    } catch {
      setTrace([])
    }
  }, [])

  useEffect(() => {
    listDesignTasks().then(setRecent).catch(() => undefined)
  }, [])

  useEffect(() => {
    if (!designId) return
    let cancelled = false
    const tick = async () => {
      try {
        const next = await getDesignTask(designId)
        if (cancelled) return
        setTask(next)
        setParams({ design: designId }, { replace: true })
        if (next.running) {
          timer.current = window.setTimeout(tick, 1500)
        } else {
          await loadArtifacts(designId)
          listDesignTasks().then(setRecent).catch(() => undefined)
        }
      } catch (e) {
        if (!cancelled) setError(errMsg(e))
      }
    }
    tick()
    return () => {
      cancelled = true
      if (timer.current) window.clearTimeout(timer.current)
    }
    // pollKey 用于用户补充输入/重试后重启轮询。
  }, [designId, pollKey, loadArtifacts, setParams])

  const start = async (text: string) => {
    setError(null)
    setBusy(true)
    setEvidence(null)
    setArtifacts({})
    setTrace([])
    try {
      const created = await createDesignTask({
        requirement: text,
        source_impedance: Number(sourceImpedance) || undefined,
        load: Number(loadImpedance) || undefined,
      })
      setTask(created)
      setDesignId(created.design_id)
      setPollKey((key) => key + 1)
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setBusy(false)
    }
  }

  const supply = async () => {
    if (!designId) return
    setError(null)
    try {
      await supplyDesignInputs(designId, {
        source_impedance: Number(sourceImpedance) || undefined,
        load: Number(loadImpedance) || undefined,
      })
      setPollKey((key) => key + 1)
    } catch (e) {
      setError(errMsg(e))
    }
  }

  const retry = async () => {
    if (!designId) return
    setError(null)
    try {
      await retryDesignTask(designId, {
        source_impedance: Number(sourceImpedance) || undefined,
        load: Number(loadImpedance) || undefined,
      })
      setPollKey((key) => key + 1)
    } catch (e) {
      setError(errMsg(e))
    }
  }

  const modify = async () => {
    if (!designId || !task) return
    setError(null)
    try {
      const child = await modifyDesignTask(designId, {
        requirement: modifyText,
        change: { refdes: 'C1', new_device_key: 'C_22N', new_value: '22nF' },
      })
      setTask(child)
      setDesignId(child.design_id)
      setPollKey((key) => key + 1)
    } catch (e) {
      setError(errMsg(e))
    }
  }

  const needsInput = task?.stages.find((stage) => stage.status === 'NEEDS_INPUT')
  const blocked = task
    ? task.stages.find((stage) => stage.status === 'BLOCKED' || stage.status === 'VALIDATION_FAILED') ??
      (task.overall_status === 'BLOCKED' ? task.stages.find((stage) => stage.current_attempt > 0) : undefined)
    : undefined
  const comparison = artifacts.comparison_report?.comparison
  const parameter = artifacts.parameter_report
  const manifest = artifacts.eda_manifest
  const validation = artifacts.validation_report
  const plan = artifacts.schematic_plan?.schematic_plan
  const spice = artifacts.spice_report?.result
  const needsInputLast = needsInput?.attempts[needsInput.attempts.length - 1]
  const blockedLast = blocked?.attempts[blocked.attempts.length - 1]

  return (
    <div>
      <h1>AI 电路设计</h1>
      <p className="page-sub">
        真实链路：自然语言需求 → Requirement IR → 拓扑 → 参数 → 真实器件选型 → SPICE →
        方案比较 → 真实 EDA 原理图 → 网表与保存重开验证。所有状态来自后端统一编排器与执行 Trace。
      </p>

      {error && <div className="alert alert--error">请求失败：{error}</div>}

      <div className="card">
        <h2>1. 描述电路需求</h2>
        <div className="field">
          <label>自然语言需求</label>
          <textarea
            className="textarea"
            value={requirement}
            onChange={(event) => setRequirement(event.target.value)}
            placeholder="例如：RC低通滤波器，截止频率2kHz"
          />
        </div>
        <div className="design-form-grid">
          <div className="field">
            <label>源阻抗 Rs（Ω）</label>
            <input
              className="input"
              value={sourceImpedance}
              onChange={(event) => setSourceImpedance(event.target.value)}
            />
          </div>
          <div className="field">
            <label>负载 Rl（Ω）</label>
            <input
              className="input"
              value={loadImpedance}
              onChange={(event) => setLoadImpedance(event.target.value)}
            />
          </div>
        </div>
        <div className="design-actions">
          <button className="btn" disabled={busy} onClick={() => start(requirement)}>
            {busy ? '创建中…' : '开始设计'}
          </button>
          <button
            className="btn btn--ghost"
            disabled={busy}
            onClick={() => {
              setRequirement('RC低通滤波器，截止频率1kHz')
              start('RC低通滤波器，截止频率1kHz')
            }}
          >
            使用 1kHz 备用案例
          </button>
          {designId && (
            <button className="btn btn--ghost" onClick={() => setPollKey((key) => key + 1)}>
              刷新状态
            </button>
          )}
        </div>
        <p className="design-hint">
          缺少源阻抗或负载时，系统返回 NEEDS_INPUT，不会把缺失参数当作 0 或理想值。补充后沿用同一 design_id 继续。
        </p>
      </div>

      {task && (
        <div className="card">
          <div className="design-title-row">
            <h2 style={{ margin: 0 }}>2. 设计任务</h2>
            <span className={statusClass(task.overall_status)}>{STATUS_LABELS[task.overall_status] ?? task.overall_status}</span>
          </div>
          <div className="detail-meta">
            <div className="cell"><div className="k">Design ID</div><div className="v mono">{task.design_id}</div></div>
            <div className="cell"><div className="k">任务类型</div><div className="v">{task.task_type}</div></div>
            <div className="cell"><div className="k">后台执行</div><div className="v">{task.running ? '是（真实执行中）' : '否'}</div></div>
            <div className="cell"><div className="k">当前阶段</div><div className="v">{task.current_stage ? STAGE_LABELS[task.current_stage] ?? task.current_stage : '—'}</div></div>
            <div className="cell"><div className="k">更新时间</div><div className="v">{new Date(task.updated_at).toLocaleString()}</div></div>
            <div className="cell"><div className="k">产物数</div><div className="v">{task.artifacts.length}</div></div>
          </div>
          <div className="design-req">{task.requirement.text}</div>
          <div className="design-dir mono">{task.design_dir}</div>
        </div>
      )}

      {task && needsInput && (
        <div className="card card--warn">
          <h2>3. 需要补充设计条件</h2>
          <p className="design-hint">{needsInputLast?.error?.message ?? '缺少必要输入'}</p>
          <div className="design-form-grid">
            <div className="field">
              <label>源阻抗 Rs（Ω）</label>
              <input className="input" value={sourceImpedance} onChange={(e) => setSourceImpedance(e.target.value)} />
            </div>
            <div className="field">
              <label>负载 Rl（Ω）</label>
              <input className="input" value={loadImpedance} onChange={(e) => setLoadImpedance(e.target.value)} />
            </div>
          </div>
          <button className="btn" onClick={supply}>补充并继续（同一 design_id）</button>
        </div>
      )}

      {task && (
        <div className="card">
          <h2>4. 阶段状态</h2>
          <div className="stage-list">
            {task.stages.map((stage: DesignStage) => {
              const last = stage.attempts[stage.attempts.length - 1]
              return (
                <div key={stage.stage_key} className="stage-row">
                  <div className="stage-row__name">
                    <strong>{STAGE_LABELS[stage.stage_key] ?? stage.stage_key}</strong>
                    <span className="mono stage-key">{stage.stage_key}</span>
                  </div>
                  <div className="stage-row__status">
                    <span className={statusClass(stage.status)}>{STATUS_LABELS[stage.status] ?? stage.status}</span>
                    {stage.current_attempt > 0 && <span className="stage-attempt">attempt {stage.current_attempt}</span>}
                  </div>
                  <div className="stage-row__detail">
                    {last?.error ? (
                      <span className="stage-error">
                        {last.error.code}：{last.error.message}
                        {last.error.detail_ref && (
                          <button className="link-btn" onClick={() => loadEvidence(last.error!.detail_ref!)}>
                            查看证据
                          </button>
                        )}
                      </span>
                    ) : (
                      <span className="stage-ok">{stage.status === 'PASS' ? '完成' : '—'}</span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
          {task.overall_status === 'BLOCKED' && blocked && (
            <div className="alert alert--error" style={{ marginTop: 14 }}>
              阻塞原因：{blockedLast?.error?.code} — {blockedLast?.error?.message}
              {blockedLast?.error?.detail_ref && (
                <button className="link-btn" onClick={() => loadEvidence(blockedLast.error!.detail_ref!)}>
                  查看探测证据
                </button>
              )}
              <button className="link-btn" onClick={retry}>用当前输入重试</button>
            </div>
          )}
        </div>
      )}

      {parameter && (
        <div className="card">
          <h2>5. 参数与真实器件候选</h2>
          <div className="detail-meta">
            <div className="cell"><div className="k">目标截止</div><div className="v">{fmt(parameter.target_hz, 1)} Hz</div></div>
            <div className="cell"><div className="k">组合数</div><div className="v">{parameter.combination_count}</div></div>
            <div className="cell"><div className="k">可行组合</div><div className="v">{parameter.viable_count}</div></div>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>排名</th><th>电阻</th><th>电容</th><th>实际 fc</th><th>误差</th><th>负载偏移</th><th>结论</th>
              </tr>
            </thead>
            <tbody>
              {(parameter.candidates ?? []).slice(0, 8).map((item: Bag) => (
                <tr key={item.candidate_id}>
                  <td>{item.rank ?? '—'}</td>
                  <td>{item.r_key}（{item.r_nominal}）</td>
                  <td>{item.c_key}（{item.c_nominal}）</td>
                  <td>{fmt(item.cutoff_hz, 1)} Hz</td>
                  <td>{fmt(item.error_pct)}%</td>
                  <td>{fmt(item.loading_shift_pct)}%</td>
                  <td>{item.viable ? '可行' : (item.reject_reasons ?? []).join('；')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {comparison && (
        <div className="card">
          <h2>6. 多方案比较</h2>
          <p className="design-hint">
            推荐：<strong>{comparison.recommended_option_id ?? '—'}</strong>；
            {artifacts.comparison_report?.tie_break}
          </p>
          <table className="table">
            <thead>
              <tr><th>方案</th><th>状态</th><th>加权得分</th><th>覆盖率</th><th>硬约束失败</th><th>说明</th></tr>
            </thead>
            <tbody>
              {(comparison.options ?? []).map((option: Bag) => (
                <tr key={option.option_id}>
                  <td className="mono">{option.option_id}{option.recommended ? ' ★' : ''}</td>
                  <td>{option.status}</td>
                  <td>{option.weighted_score == null ? '—' : fmt(option.weighted_score, 3)}</td>
                  <td>{option.coverage == null ? '—' : `${fmt(option.coverage * 100, 0)}%`}</td>
                  <td>{(option.hard_failures ?? []).map((f: Bag) => f.constraint_id).join(', ') || '—'}</td>
                  <td>{(option.pros ?? []).join('；') || (option.cons ?? []).join('；')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {spice && (
        <div className="card">
          <h2>7. SPICE 验证</h2>
          <div className="detail-meta">
            <div className="cell"><div className="k">状态</div><div className="v">{spice.status}</div></div>
            {(spice.measurements ?? []).map((m: Bag) => (
              <div className="cell" key={m.name}>
                <div className="k">{m.name}</div>
                <div className="v">{fmt(m.value, 3)} {m.unit}（{m.status}）</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {manifest && (
        <div className="card">
          <h2>8. 真实 EDA 工程</h2>
          <div className="detail-meta">
            <div className="cell"><div className="k">工程名</div><div className="v">{manifest.project?.name}</div></div>
            <div className="cell"><div className="k">创建方式</div><div className="v">{manifest.project_creation?.mode ?? '—'}</div></div>
            <div className="cell"><div className="k">器件 / 引脚</div><div className="v">{manifest.placement?.components} / {manifest.placement?.pins}</div></div>
            <div className="cell"><div className="k">布线路径 / 线段</div><div className="v">{manifest.wire?.plannedPaths} / {manifest.wire?.plannedSegments}</div></div>
            <div className="cell"><div className="k">网表验证</div><div className="v">{validation?.netlist?.pass ? 'PASS' : '—'}</div></div>
            <div className="cell"><div className="k">保存重开</div><div className="v">{validation?.persistence?.identical ? '一致' : '—'}</div></div>
          </div>
          <div className="design-dir mono">工程：{manifest.eprj3}</div>
          <div className="design-dir mono">原理图：{manifest.esch2}</div>
          {validation && (
            <pre className="json" style={{ maxHeight: 260 }}>
              {JSON.stringify({ netlist: validation.netlist, persistence: validation.persistence, ok: validation.ok }, null, 2)}
            </pre>
          )}
        </div>
      )}

      {plan && (
        <div className="card">
          <h2>9. 工程可理解性与可编辑性</h2>
          <p className="design-hint">
            以下布局与网络来自真实生成的 SchematicPlan，可在嘉立创 EDA 中打开工程继续编辑。
          </p>
          <table className="table">
            <thead><tr><th>位号</th><th>器件</th><th>值</th><th>坐标</th><th>网络</th></tr></thead>
            <tbody>
              {(plan.components ?? []).map((comp: Bag) => (
                <tr key={comp.refdes}>
                  <td>{comp.refdes}</td>
                  <td>{comp.device_key}</td>
                  <td>{comp.value}</td>
                  <td className="mono">{fmt(comp.placement?.x, 0)}, {fmt(comp.placement?.y, 0)}</td>
                  <td>
                    {(plan.netlist_plan?.nets ?? [])
                      .filter((net: Bag) => (net.pins ?? []).some((pin: Bag) => pin.refdes === comp.refdes))
                      .map((net: Bag) => net.name)
                      .join(', ')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="design-hint">
            网络：{(plan.netlist_plan?.nets ?? []).map((net: Bag) => `${net.name}(${(net.pins ?? []).length})`).join(' · ')}
          </div>
        </div>
      )}

      {task?.overall_status === 'PASS' && (
        <div className="card">
          <h2>10. 修改并复验</h2>
          <p className="design-hint">
            修改会在真实工程副本中执行，保留父工程 SHA256，并重新做网表与保存重开验证。
          </p>
          <div className="field">
            <label>修改需求</label>
            <input className="input" value={modifyText} onChange={(e) => setModifyText(e.target.value)} />
          </div>
          <button className="btn" onClick={modify}>创建修改任务</button>
        </div>
      )}

      {task && (
        <div className="card">
          <div className="design-title-row">
            <h2 style={{ margin: 0 }}>11. 执行 Trace</h2>
            <button className="btn btn--ghost" onClick={() => setShowRawTrace((value) => !value)}>
              {showRawTrace ? '显示表格' : '显示原始 JSON'}
            </button>
          </div>
          <p className="design-hint">
            Trace 状态：{task.trace.status}；事件 {task.trace.events_written}；最后 seq {task.trace.last_seq}
          </p>
          {showRawTrace ? (
            <pre className="json">{JSON.stringify(trace, null, 2)}</pre>
          ) : (
            <table className="table">
              <thead><tr><th>seq</th><th>阶段</th><th>事件</th><th>状态</th><th>attempt</th><th>时间</th></tr></thead>
              <tbody>
                {trace.filter((event) => event.event_type === 'STAGE_START' || event.event_type === 'STAGE_END').map((event) => (
                  <tr key={String(event.seq)}>
                    <td>{String(event.seq)}</td>
                    <td>{STAGE_LABELS[String(event.stage)] ?? String(event.stage)}</td>
                    <td>{String(event.event_type)}</td>
                    <td>{String(event.status)}</td>
                    <td>{String(event.attempt ?? '—')}</td>
                    <td>{event.ts ? new Date(String(event.ts)).toLocaleTimeString() : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {evidence && (
        <div className="card">
          <div className="design-title-row">
            <h2 style={{ margin: 0 }}>证据文件</h2>
            <button className="btn btn--ghost" onClick={() => setEvidence(null)}>关闭</button>
          </div>
          <div className="mono design-dir">{evidence.path}</div>
          <pre className="json">{JSON.stringify(evidence.content, null, 2)}</pre>
        </div>
      )}

      <div className="card">
        <h2>最近设计任务</h2>
        {recent.length === 0 ? (
          <p className="design-hint">暂无任务。创建后这里会显示真实执行状态。</p>
        ) : (
          <table className="table">
            <thead><tr><th>Design ID</th><th>需求</th><th>状态</th><th>更新时间</th><th /></tr></thead>
            <tbody>
              {recent.slice(0, 10).map((item) => (
                <tr key={item.design_id}>
                  <td className="mono">{item.design_id}</td>
                  <td>{item.requirement}</td>
                  <td><span className={statusClass(item.overall_status)}>{STATUS_LABELS[item.overall_status] ?? item.overall_status}</span></td>
                  <td>{new Date(item.updated_at).toLocaleString()}</td>
                  <td>
                    <button className="link-btn" onClick={() => { setDesignId(item.design_id); setPollKey((key) => key + 1) }}>
                      打开
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
