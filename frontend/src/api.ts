export type Destination = { kind: 'local' | 'edge' | 'cloud'; instance_id: string }
export type Direction = { rate_bits_per_s: number; propagation_delay_s: number }
export type Scenario = {
  schema_version: 2
  scenario_id: string
  destinations: { destination: Destination; nominal_cpu_cycles_per_s: number }[]
  links: { key: { origin_device_id: string; remote: Destination }; upload: Direction; download: Direction }[]
  tasks: { task_id: string; device_id: string; arrival_time_s: number; deadline_time_s: number }[]
}
export type Policy = { name: string; available: boolean; reason: string | null; configuration: object }
export type Run = {
  id: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  policy: string
  created_at: string
  started_at: string | null
  finished_at: string | null
  wall_seconds: number | null
  error: { code: string; message: string } | null
}
export type Snapshot = {
  task_id: string
  status: string
  deadline_outcome: string
  failure_reason: string | null
  reservation_id?: string | null
  allocated_cpu_cycles_per_s?: number | null
  assignment: { destination: Destination; tier: string } | null
  compute_queue_entry_time_s: number | null
  upload_start_time_s: number | null
  upload_completion_time_s: number | null
  execution_start_time_s: number | null
  compute_completion_time_s: number | null
  download_start_time_s: number | null
  download_completion_time_s: number | null
  terminal_time_s: number | null
}
export type Result = {
  schema_version: 1
  run: Run
  scenario: Scenario
  policy_configuration: object
  provenance: object
  simulation: {
    schema_version: 2
    tasks: Snapshot[]
    metrics: {
      submitted_tasks: number
      completed_tasks: number
      expired_tasks: number
      rejected_tasks: number
      deadline_applicable_tasks: number
      deadline_misses: number
      on_time_completions: number
      completion_rate: number | null
      deadline_miss_rate: number | null
      mean_end_to_end_latency_s: number | null
      p95_end_to_end_latency_s: number | null
      makespan_s: number | null
      throughput_tasks_per_s: number | null
      upload: StageStats
      download: StageStats
      compute: StageStats
      queue_wait: StageStats
      destinations: { destination: Destination; admitted_tasks: number; cpu_utilization: number | null }[]
      cpu_tiers: Record<string, number>
    }
  }
  energy: {
    total_j: number
    device_j: number
    mean_j_per_submitted: number | null
    j_per_completed: number | null
    j_per_on_time_completed: number | null
    breakdown: Record<string, number>
  }
  power_w: Record<string, number>
}
type StageStats = { count: number; mean_s: number | null }
export type RunDetail = Pick<Result, 'run' | 'scenario' | 'policy_configuration' | 'provenance'>
export type Statistic = { mean: number | null; sample_sd: number | null; n: number }
export type Summary = Record<string, Record<string, Statistic>>
export type Identity = { candidate: string; learner_seed: number; checkpoint_sha256: string }
export type Benchmark = {
  summary: Summary
  conditions: Record<string, Summary>
  reference: string
  optimized: string
  final_sha256: string
  protocol_sha256: string
  selection_sha256: string
  provenance: object
  power_w: Record<string, number>
  aggregation: string
  final_seeds: number[]
  tasks_per_workload: number
  run_count: number
  models: Record<string, Identity>
}
export type ValidationPoint = { seed: number; reward: number; metrics: { completion_rate: number | null; deadline_miss_rate: number | null } }
export type Training = Identity & {
  configuration: object
  provenance: object
  report_sha256: string
  wall_seconds: number
  environment_steps: number
  optimizer_updates: number
  validation_before?: ValidationPoint[]
  validation_after?: ValidationPoint[]
  episodes: { seed: number; reward: number; epsilon_end: number; mean_loss: number | null }[]
}

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, options)
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(response.status, data?.error?.message ?? `Request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}

export function post<T>(path: string, data: object): Promise<T> {
  return api<T>(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
}

export function number(value: number | null, digits = 2): string {
  return value == null ? '—' : new Intl.NumberFormat('en', { maximumFractionDigits: digits }).format(value)
}

export function percent(value: number | null): string {
  return value == null ? '—' : `${(value * 100).toFixed(2)}%`
}

export const policyNames: Record<string, string> = {
  explicit: 'Explicit assignments',
  'local-only': 'Local only',
  'edge-only': 'Edge only',
  'cloud-only': 'Cloud only',
  'earliest-delivery': 'Earliest delivery',
  reference_dqn: 'Reference DQN',
  optimized_dqn: 'Optimized DQN',
}
