import { CircleHelp, Inbox } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api, ApiError } from './api'

export function useResource<T>(path: string | null) {
  const [state, setState] = useState<{ path: string; data?: T; error?: string; missing?: boolean }>()
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    api<T>(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setState({ path, data }) })
      .catch((error: Error) => {
        if (!controller.signal.aborted) {
          setState({ path, error: error.message, missing: error instanceof ApiError && error.status === 404 })
        }
      })
    return () => controller.abort()
  }, [path])
  return state?.path === path ? state : undefined
}

export function Panel({ title, subtitle, action, children }: { title: string; subtitle?: string; action?: ReactNode; children: ReactNode }) {
  return <section className="panel"><header><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>{children}</section>
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><Inbox size={25} aria-hidden="true" /><strong>{title}</strong>{children}</div>
}

export function Notice({ error, children }: { error?: boolean; children: ReactNode }) {
  return <div className={error ? 'notice error' : 'notice'} role={error ? 'alert' : 'status'}>
    <CircleHelp size={17} aria-hidden="true" /><div>{children}</div>
  </div>
}

export function KPI({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <div className="kpi"><span>{label}</span><b>{value}</b><small>{detail}</small></div>
}

export function Evidence({ data, label = 'Configuration and provenance' }: { data: object; label?: string }) {
  return <details><summary>{label}</summary><pre>{JSON.stringify(data, null, 2)}</pre></details>
}
