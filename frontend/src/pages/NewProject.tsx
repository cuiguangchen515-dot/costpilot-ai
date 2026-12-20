import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createProject } from '../services/api'
import type { ApiErrorBody } from '../types'

export function NewProject() {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [author, setAuthor] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const nav = useNavigate()

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim()) return
    setBusy(true); setErr(null)
    try {
      const created = await createProject({ name: name.trim(), description, author })
      nav(`/projects/${created.id}`)
    } catch (e: any) {
      const body = e?.response?.data as ApiErrorBody | undefined
      setErr(body?.error?.message ?? e?.message ?? String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <h1>新建硬件项目</h1>
      <p className="page-sub">创建一个空的 CostPilot 工程（Project 实体），真实写入后端存储。不会生成任何虚假设计内容。</p>

      <div className="card" style={{ maxWidth: 560 }}>
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="name">项目名称 *</label>
            <input id="name" className="input" value={name}
              onChange={(e) => setName(e.target.value)} placeholder="例如：呼吸灯_555"
              maxLength={120} autoFocus />
          </div>
          <div className="field">
            <label htmlFor="desc">描述</label>
            <textarea id="desc" className="textarea" value={description}
              onChange={(e) => setDescription(e.target.value)} placeholder="可选：工程用途、关键指标…" />
          </div>
          <div className="field">
            <label htmlFor="author">负责人</label>
            <input id="author" className="input" value={author}
              onChange={(e) => setAuthor(e.target.value)} placeholder="可选" />
          </div>
          {err && <div className="alert alert--error">{err}</div>}
          <button className="btn" type="submit" disabled={busy || !name.trim()}>
            {busy ? '创建中…' : '创建项目'}
          </button>
        </form>
      </div>
    </div>
  )
}
