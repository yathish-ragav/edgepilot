import { useEffect, useRef } from 'react'
import type { Data, Layout } from 'plotly.js'

const axis = { gridcolor: '#30302e', zerolinecolor: '#55534e', tickfont: { color: '#bbb9b2', size: 11 } }

export function Chart({ data, layout, label, explore = false }: {
  data: Data[]; layout: Partial<Layout>; label: string; explore?: boolean
}) {
  const target = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const node = target.current
    if (!node) return
    const plotNode = document.createElement('div')
    node.replaceChildren(plotNode)
    let disposed = false
    let purge: (() => void) | undefined
    void import('plotly.js-basic-dist-min').then(async (plot) => {
      if (disposed) return
      await plot.newPlot(plotNode, data, {
        margin: { t: 14, l: 56, b: 49, r: 22 },
        paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
        font: { color: '#bbb9b2', family: 'Inter Variable, Inter, Geist, system-ui, sans-serif', size: 11 },
        legend: { orientation: 'h', x: 0, y: 1.12 },
        hoverlabel: { bgcolor: '#181816', bordercolor: '#55534e', font: { color: '#f2efe9' } },
        ...layout, xaxis: { ...axis, ...layout.xaxis }, yaxis: { ...axis, ...layout.yaxis },
      }, { responsive: true, displayModeBar: explore, displaylogo: false, staticPlot: !explore && !data.length })
      if (disposed) plot.purge(plotNode)
      else purge = () => { plot.purge(plotNode) }
    }).catch(() => {
      if (!disposed) plotNode.textContent = 'Chart could not be drawn.'
    })
    return () => { disposed = true; purge?.() }
  }, [data, layout, explore])
  return <div ref={target} className="chart" role={explore ? 'group' : 'img'} aria-label={label} />
}
