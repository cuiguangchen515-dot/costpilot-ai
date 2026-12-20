import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { deleteProject, getProject } from '../services/api'
import type { Project } from '../types'

export function ProjectDetail() {
  const { id } = useParams<{ id: string }>()
  const [proj, setProj] = useState<Project | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const nav = useNavigate()

  useEffect(() => {
    if (!id) return
    getProject(id).then(setProj).catch((e) => setErr(e?.message ?? String(e)))
  }, [id])

  async function remove() {
    if (!id) return
    if (!window.confirm('确定删除该项目？此操作不可恢复。')) return
    try { await deleteProject(id); nav('/') }
    catch (e: any) { setErr(e?.message ?? String(e)) }
  }

  if (err) return <div className="card"><div className="alert alert--error">加载失败：{err}</div></div>
  if (!proj) return <div className="card spin">加载中…</div>

  const stats = {
    schematics: Array.isArray(proj.schematics) ? proj.schematics.length : 0,
    pcbs: Array.isArray(proj.pcbs) ? proj.pcbs.length : 0,
    constraints: Array.isArray(proj.constraints) ? proj.constraints.length : 0,
  }

  return (
    <div>
      <h1>{proj.name}</h1>
      <p className="page-sub">{proj.description || '（无描述）'}</p>

      <div className="detail-meta">
        <div className="cell"><div className="k">项目 ID</div><div className="v mono">{proj.id}</div></div>
        <div className="cell"><div className="k">负责人</div><div className="v">{proj.author || '—'}</div></div>
        <div className="cell"><div className="k">更新时间</div><div className="v">{new Date(proj.updated_at).toLocaleString()}</div></div>
        <div className="cell"><div className="k">原理图数</div><div className="v">{stats.schematics}</div></div>
        <div className="cell"><div className="k">PCB 数</div><div className="v">{stats.pcbs}</div></div>
        <div className="cell"><div className="k">约束数</div><div className="v">{stats.constraints}</div></div>
      </div>

      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <h2 style={{ margin: 0 }}>工程数据（原始 JSON）</h2>
          <button className="btn btn--danger" onClick={remove}>删除项目</button>
        </div>
        <pre className="json">{JSON.stringify(proj, null, 2)}</pre>
      </div>
    </div>
  )
}
