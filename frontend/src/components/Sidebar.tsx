import { NavLink } from 'react-router-dom'

interface NavItem {
  to: string
  label: string
  desc: string
}

const NAV: NavItem[] = [
  { to: '/', label: '项目总览', desc: '现有项目列表' },
  { to: "/studio", label: "对话设计", desc: "需求追问与原生工程" },
  { to: '/new', label: '新建硬件项目', desc: '创建空工程' },
  { to: '/import', label: '导入 EDA 工程', desc: '导入 .eprj3/.epru' },
  { to: '/ai-design', label: 'AI 电路设计', desc: '自然语言生成原理图' },
  { to: '/schematic', label: '原理图查看', desc: '查看与编辑原理图' },
  { to: '/pcb', label: 'PCB 布局布线', desc: '自动布局与交付核验' },
  { to: '/layers', label: '多层与器件库', desc: '逐层查看与型号检索' },
  { to: '/optimization', label: '方案差异', desc: '三档方案与约束' },
  { to: '/cost', label: '成本估算', desc: '参考价与估算用量' },
  { to: '/validation', label: '验证报告', desc: '六类电路与异常复核' },
]

export function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar__brand">
        <span className="sidebar__logo">CP</span>
        <div>
          <div className="sidebar__title">CostPilot AI</div>
          <div className="sidebar__subtitle">硬件设计智能体</div>
        </div>
      </div>
      <nav className="sidebar__nav">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            className={({ isActive }) => 'sidebar__item' + (isActive ? ' is-active' : '')}
          >
            <span className="sidebar__item-label">{item.label}</span>
            <span className="sidebar__item-desc">{item.desc}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar__footer">S9 · 评审预览</div>
    </aside>
  )
}
