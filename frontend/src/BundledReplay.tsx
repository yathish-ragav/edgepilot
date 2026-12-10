import { useEffect, useState } from 'react'
import { Notice } from './components'
import { Replay } from './Replay'
import type { ReplayRecording } from './replay'

export function BundledReplay() {
  const [state, setState] = useState<{ recording?: ReplayRecording; error?: string }>({})
  useEffect(() => {
    const abort = new AbortController()
    void fetch('/evidence/remote-demo.json', { signal: abort.signal }).then(async response => {
      if (!response.ok) throw new Error('Recording unavailable')
      const { scenario, tasks } = await response.json()
      setState({ recording: { scenario, simulation: { tasks } } })
    }).catch(() => {
      if (!abort.signal.aborted) setState({ error: 'The bundled recording could not be loaded.' })
    })
    return () => abort.abort()
  }, [])
  return state.recording ? <Replay result={state.recording} label="Bundled simulation recording" policy="explicit" />
    : state.error ? <Notice error>{state.error}</Notice> : <Notice>Loading the bundled recording…</Notice>
}
