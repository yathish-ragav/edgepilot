// Schedule only while the browser tab is visible. A callback returning no delay
// goes idle until the tab is shown again, or until stopped after a terminal run.
export function visiblePolling(check: () => Promise<number | undefined>, signal: AbortSignal) {
  let timer: ReturnType<typeof setTimeout> | undefined
  let inFlight = false
  let resumeAfterRequest = false
  let stopped = false

  async function refresh() {
    if (document.hidden || inFlight || signal.aborted || stopped) return
    inFlight = true
    let delay: number | undefined
    try {
      delay = await check()
    } finally {
      inFlight = false
      const resume = resumeAfterRequest
      resumeAfterRequest = false
      if (!stopped && !signal.aborted && !document.hidden) {
        if (resume) void refresh()
        else if (delay != null) timer = setTimeout(() => { void refresh() }, delay)
      }
    }
  }

  function onVisibility() {
    clearTimeout(timer)
    if (inFlight) resumeAfterRequest = !document.hidden
    else void refresh()
  }

  function stop() {
    stopped = true
    clearTimeout(timer)
    document.removeEventListener('visibilitychange', onVisibility)
  }

  document.addEventListener('visibilitychange', onVisibility)
  void refresh()
  return stop
}
