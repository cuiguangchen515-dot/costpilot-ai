import type { ReactNode } from 'react'

interface EmptyStateProps {
  title: string
  description: string
  icon?: ReactNode
}

/** Honest placeholder for pages whose engine is not implemented in Phase 1.
 *  Deliberately shows "not implemented" instead of fabricated design data. */
export function EmptyState({ title, description, icon }: EmptyStateProps) {
  return (
    <div className="empty-state">
      {icon ? <div className="empty-state__icon">{icon}</div> : null}
      <h2>{title}</h2>
      <p>{description}</p>
      <div className="empty-state__badge">Phase 1 · 尚未实现</div>
    </div>
  )
}
