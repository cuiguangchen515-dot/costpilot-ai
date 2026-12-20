import { EmptyState } from '../components/EmptyState'

export function ImportProject() {
  return (
    <EmptyState
      title="导入 EDA 工程"
      description="导入嘉立创 EDA 工程（.eprj3 / .epru）并解析为统一数据模型。该解析器将在第二阶段实现；当前阶段不会读取或伪造任何 EDA 文件内容。"
    />
  )
}
