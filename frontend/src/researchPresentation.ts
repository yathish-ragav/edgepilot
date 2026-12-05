export function policyColor(policy: string) {
  switch (policy) {
    case 'optimized_dqn': return '#d2b47f'
    case 'reference_dqn': return '#a59c8c'
    case 'earliest-delivery': return '#8eaa91'
    default: return '#777773'
  }
}

export function pointsDifference(value: number | null, reference: number | null) {
  if (value == null || reference == null) return null
  const difference = (value - reference) * 100
  return `${difference > 0 ? '+' : difference < 0 ? '−' : ''}${Math.abs(difference).toFixed(2)} pp`
}

export function rollingMean(values: (number | null)[], window: number) {
  return values.map((value, index) => {
    if (value == null || index + 1 < window) return null
    const observed = values.slice(index - window + 1, index + 1).filter(value => value != null)
    return observed.reduce((total, value) => total + value, 0) / observed.length
  })
}

export function focusTimeRange(times: (number | null | undefined)[]): [number, number] {
  const observed = times.filter(value => value != null)
  if (!observed.length) return [0, 1]
  const first = Math.min(...observed)
  const last = Math.max(...observed)
  const padding = (last - first) * 0.08 || 0.05
  return [Math.max(0, first - padding), last + padding]
}
