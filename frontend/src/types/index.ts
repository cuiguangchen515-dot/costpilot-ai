// Frontend mirrors of the backend data model. Only the fields the UI consumes
// are typed strictly; nested engineering entities are kept as `unknown` so the
// frontend cannot drift from the Pydantic source of truth in app/models.

export interface ProjectSummary {
  id: string
  name: string
  created_at: string
  updated_at: string
}

export interface ProjectCreate {
  name: string
  description?: string
  author?: string
}

export interface Project {
  id: string
  name: string
  description: string
  author: string
  created_at: string
  updated_at: string
  schematics: unknown[]
  pcbs: unknown[]
  bom: unknown | null
  constraints: unknown[]
  changes: unknown[]
  validations: unknown[]
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details?: unknown
  }
}

// ---- P0 design tasks ----
export type DesignStatus =
  | 'CREATED'
  | 'RUNNING'
  | 'PASS'
  | 'NEEDS_INPUT'
  | 'UNSUPPORTED'
  | 'BLOCKED'
  | 'VALIDATION_FAILED'
  | 'EXECUTION_FAILED'
  | 'FAILED'
  | 'SKIPPED'
  | 'PENDING'

export interface StageAttempt {
  attempt: number
  status: DesignStatus
  trace_status: string
  started_at: string
  finished_at: string | null
  input_refs: string[]
  output_refs: string[]
  evidence_refs: string[]
  error: { code: string; message: string; detail_ref?: string | null } | null
  change_id: string | null
}

export interface DesignStage {
  stage_key: string
  required: boolean
  applicable: boolean
  status: DesignStatus
  current_attempt: number
  applicability_reason: { code: string; detail: string } | null
  attempts: StageAttempt[]
}

export interface DesignArtifact {
  artifact_id: string
  kind: string
  path: string
  sha256: string
  bytes: number
  produced_by_stage: string
  attempt: number
}

export interface DesignTask {
  design_id: string
  task_type: 'NEW_DESIGN' | 'MODIFY_DESIGN'
  created_at: string
  updated_at: string
  requirement: { text: string; text_sha256: string; normalized: boolean }
  preferences: { profile: string; weights: Record<string, number>; source: string }
  overall_status: DesignStatus
  current_stage: string | null
  stages: DesignStage[]
  artifacts: DesignArtifact[]
  errors: { error_id: string; stage: string; attempt: number; code: string; message: string; detail_ref?: string | null }[]
  revision: number
  trace: { path: string; status: string; events_written: number; last_seq: number }
  running: boolean
  design_dir: string
}

export interface DesignSummary {
  design_id: string
  requirement: string
  overall_status: DesignStatus
  current_stage: string | null
  updated_at: string
  task_type: string
  running: boolean
}

export interface DesignCreatePayload {
  requirement: string
  source_impedance?: number | null
  load?: number | null
  weights?: Record<string, number> | null
  profile?: string
  auto_run?: boolean
}
