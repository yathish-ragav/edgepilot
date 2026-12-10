import type { Snapshot } from './api'
import { stageColors, stages } from './data'

export function StageTrack({ task, end, time }: { task: Snapshot; end: number; time?: number }) {
  const intervals = stages(task)
  const scale = (value: number) => end > 0 ? Math.max(0, Math.min(100, value / end * 100)) : 0
  const label = intervals.filter(stage => stage.start != null).map(stage =>
    `${stage.label} ${stage.start} to ${stage.end ?? 'unknown'} s${stage.canceled ? ' (canceled)' : ''}`)
  return <div className="replay-track" role="img" aria-label={label.length ? label.join(', ') : 'No recorded intervals'}>
    {intervals.map(({ label, start, end: finish, canceled }) => start != null && finish != null &&
      <span key={label} className={finish === start ? 'replay-zero' : 'replay-interval'}
        title={`${label} · ${start}–${finish} s${canceled ? ' (canceled)' : ''}`}
        style={{ left: `${scale(start)}%`, width: finish === start ? undefined : `${scale(finish) - scale(start)}%`, background: stageColors[label] }} />)}
    {time != null && <i className="replay-cursor" style={{ left: `${scale(time)}%` }} />}
  </div>
}
