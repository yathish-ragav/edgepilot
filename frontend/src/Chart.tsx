import { useEffect, useRef, useState } from 'react'
import type { Data, Layout } from 'plotly.js'

const axis = { gridcolor: '#3b3b37', zerolinecolor: '#686761', tickfont: { color: '#ded9ce', size: 12 } }

export function Chart({ data, layout, label, explore = false }: {
  data: Data[]; layout: Partial<Layout>; label: string; explore?: boolean
}) {
  const container = useRef<HTMLDivElement>(null)
  const target = useRef<HTMLDivElement>(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    const node = container.current
    const plotNode = target.current
    if (!node || !plotNode) return
    let disposed = false
    const plotModule = import('plotly.js-basic-dist-min')
    let width = node.clientWidth
    const observer = new ResizeObserver(() => {
      const next = node.clientWidth
      if (!next || next === width || !plotNode.classList.contains('js-plotly-plot')) return
      width = next
      void plotModule.then(plot => !disposed && plot.Plots.resize(plotNode)).catch(() => {})
    })
    observer.observe(node)
    return () => {
      disposed = true
      observer.disconnect()
      void plotModule.then(plot => plot.purge(plotNode)).catch(() => {})
    }
  }, [])
  useEffect(() => {
    const plotNode = target.current
    if (!plotNode) return
    let canceled = false
    void import('plotly.js-basic-dist-min').then(async plot => {
      if (canceled) return
      await plot.react(plotNode, data, {
        margin: { t: 14, l: 56, b: 49, r: 22 },
        paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
        font: { color: '#ded9ce', family: 'Inter Variable, Inter, system-ui, sans-serif', size: 12 },
        legend: { orientation: 'h', x: 0, y: 1.12 },
        hoverlabel: { bgcolor: '#242422', bordercolor: '#686761', font: { color: '#f2efe9' } },
        ...layout, xaxis: { ...axis, automargin: true, ...layout.xaxis }, yaxis: { ...axis, automargin: true, ...layout.yaxis },
      }, { displayModeBar: explore, displaylogo: false, staticPlot: !explore && !data.length })
      if (!canceled) setError(false)
    }).catch(() => {
      if (!canceled) setError(true)
    })
    return () => { canceled = true }
  }, [data, layout, explore])
  return <div ref={container} className="chart" role={explore ? 'group' : 'img'} aria-label={label} style={{ minHeight: layout.height }}>
    <div ref={target} />
    {error && <p>Chart could not be drawn.</p>}
  </div>
}
