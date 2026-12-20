import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { listProjects } from '../services/api'
import type { ProjectSummary } from '../types'

function fmt(iso: string): string {
  try { return new Date(iso).toLocaleString() } catch { return iso }
}

export function Dashboard() {
  const [rows, setRows] = useState<ProjectSummary[] | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    listProjects()
      .then(setRows)
      .catch((e) => setErr(e?.message ?? String(e)))
  }, [])

  return (
    <div>
      <h1>项目总览</h1>
      <p className="page-sub">所有 CostPilot 工程项目。数据来自后端 <span className="mono">/api/projects</span>。</p>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <table className="table">
          <thead>
            <tr>
              <th>项目名称</th>
              <th>项目 ID</th>
              <th>创建时间</th>
              <th>更新时间</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {err && (
              <tr><td colSpan={5}>
                <div className="alert alert--error" style={{ margin: 0 }}>
                  无法加载项目列表：{err}（请确认后端已启动在 8000 端口）
                </div>
              </td></tr>
            )}
            {!err && rows !== null && rows.length === 0 && (
              <tr><td colSpan={5} style={{ textAlign: 'center', color: 'var(--muted)', padding: 40 }}>
                暂无项目。前往「新建硬件项目」创建第一个工程。
              </td></tr>
            )}
            {rows?.map((p) => (
              <tr key={p.id}>
                <td><Link to={`/projects/${p.id}`}>{p.name}</Link></td>
                <td className="mono" style={{ fontSize: 12 }}>{p.id}</td>
                <td>{fmt(p.created_at)}</td>
                <td>{fmt(p.updated_at)}</td>
                <td style={{ textAlign: 'right' }}><Link to={`/projects/${p.id}`}>查看 →</Link></td>
              </tr>
            ))}
            {rows === null && !err && (
              <tr><td colSpan={5} style={{ textAlign: 'center', padding: 24 }} className="spin">加载中…</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
