import axios from 'axios'
import type {
  DesignArtifact,
  DesignCreatePayload,
  DesignSummary,
  DesignTask,
  Project,
  ProjectCreate,
  ProjectSummary,
} from '../types'

export const api = axios.create({
  baseURL: '/api',
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
})

export async function listProjects(): Promise<ProjectSummary[]> {
  const { data } = await api.get<ProjectSummary[]>('/projects')
  return data
}

export async function createProject(payload: ProjectCreate): Promise<Project> {
  const { data } = await api.post<Project>('/projects', payload)
  return data
}

export async function getProject(id: string): Promise<Project> {
  const { data } = await api.get<Project>(`/projects/${id}`)
  return data
}

export async function deleteProject(id: string): Promise<void> {
  await api.delete(`/projects/${id}`)
}

// ---- P0 design ----
export async function createDesignTask(payload: DesignCreatePayload): Promise<DesignTask> {
  const { data } = await api.post<DesignTask>('/design/tasks', payload)
  return data
}

export async function listDesignTasks(): Promise<DesignSummary[]> {
  const { data } = await api.get<DesignSummary[]>('/design/tasks')
  return data
}

export async function getDesignTask(id: string): Promise<DesignTask> {
  const { data } = await api.get<DesignTask>(`/design/tasks/${id}`)
  return data
}

export async function supplyDesignInputs(
  id: string,
  payload: { source_impedance?: number | null; load?: number | null; cutoff_frequency?: number | null },
): Promise<DesignTask> {
  const { data } = await api.post<DesignTask>(`/design/tasks/${id}/inputs`, payload)
  return data
}

export async function retryDesignTask(
  id: string,
  payload: { source_impedance?: number | null; load?: number | null; cutoff_frequency?: number | null } = {},
): Promise<DesignTask> {
  const { data } = await api.post<DesignTask>(`/design/tasks/${id}/retry`, payload)
  return data
}

export async function modifyDesignTask(
  id: string,
  payload: { requirement: string; change?: Record<string, unknown> | null },
): Promise<DesignTask> {
  const { data } = await api.post<DesignTask>(`/design/tasks/${id}/modify`, payload)
  return data
}

export async function listDesignArtifacts(id: string): Promise<DesignArtifact[]> {
  const { data } = await api.get<DesignArtifact[]>(`/design/tasks/${id}/artifacts`)
  return data
}

export async function getDesignArtifact<T = unknown>(id: string, kind: string): Promise<T> {
  const { data } = await api.get<T>(`/design/tasks/${id}/artifacts/${kind}`)
  return data
}

export async function getDesignTrace(id: string): Promise<Record<string, unknown>[]> {
  const { data } = await api.get<Record<string, unknown>[]>(`/design/tasks/${id}/trace`)
  return data
}

export async function getDesignFile<T = unknown>(id: string, path: string): Promise<T> {
  const { data } = await api.get<T>(`/design/tasks/${id}/files/${path}`)
  return data
}
