import { ArrowRight, ArrowUpRight, BarChart3, Play } from 'lucide-react'
import { percent } from './api'
import type { Benchmark, Result } from './api'
import { PolicyScorecard, ResearchArchive, RunEvidence } from './EvidenceWorkspace'
import { Panel } from './components'
import { pointsDifference } from './researchPresentation'

export function Overview({ benchmark, result, runUrl, loadingEvidence }: {
  benchmark?: Benchmark; result?: Result; runUrl?: string; loadingEvidence: boolean
}) {
  const leader = benchmark?.summary['earliest-delivery']
  const reference = benchmark?.summary.reference_dqn
  const optimized = benchmark?.summary.optimized_dqn
  return <div className="stack research-overview">
    <section className="product-hero">
      <div className="hero-copy">
        <h2>Where should a task run?</h2>
        <p>Configure a seeded experiment, follow its tasks through the simulator, and compare offloading policies against held-out research evidence.</p>
        <div className="hero-actions">
          <a className="button primary" href="#simulator">Configure an experiment <ArrowRight size={17}/></a>
          <a className="button" href="?recording=bundled#replay"><Play size={15}/> Watch bundled replay</a>
        </div>
      </div>
      <div className="hero-recording">
        <span className="eyebrow">Device, edge and cloud</span>
        <img src="/diagrams/replay-fabric.svg" alt="One local device connects directly to an edge node and a cloud node" width="420" height="187" fetchPriority="high" />
        <div className="hero-recording-caption"><span>Recorded example</span><strong>3 tasks · 6.5 virtual s</strong></div>
      </div>
    </section>
    {result && <RunEvidence result={result} runUrl={runUrl}/>}
    <section className="study-section" aria-label="EP-015 held-out study">
      <header><div><h2>EP-015 held-out study</h2>
        <p>{benchmark ? `${benchmark.final_seeds.length} workload seed blocks · ${benchmark.run_count} paired simulations`
          : loadingEvidence ? 'Loading held-out results…' : 'Verified benchmark unavailable'}</p></div>
        <a className="button" href="#policies"><BarChart3 size={15}/> Explore benchmarks</a>
      </header>
      {(benchmark || loadingEvidence) && <div className="comparison-summary" aria-busy={loadingEvidence}>
        <div><span>Optimized DQN completion</span><strong>{percent(optimized?.completion_rate.mean ?? null)}</strong>
          <small>{optimized && reference ? `${pointsDifference(optimized.completion_rate.mean, reference.completion_rate.mean)} vs reference DQN` : 'Comparison with reference DQN'}</small></div>
        <div><span>Optimized DQN deadline misses</span><strong>{percent(optimized?.deadline_miss_rate.mean ?? null)}</strong>
          <small>{optimized && reference ? `${pointsDifference(optimized.deadline_miss_rate.mean, reference.deadline_miss_rate.mean)} vs reference DQN` : 'Comparison with reference DQN'}</small></div>
        <div><span>Earliest delivery leads overall</span><strong>{percent(leader?.completion_rate.mean ?? null)}</strong>
          <small>Completion · {percent(leader?.deadline_miss_rate.mean ?? null)} deadline misses</small></div>
      </div>}
      {(benchmark || loadingEvidence) && <PolicyScorecard benchmark={benchmark}/>}
    </section>
    <ResearchArchive/>
  </div>
}

export function About() {
  return <div className="stack">
    <Panel title="Academic project" subtitle="EdgePilot research platform · EP-015 evidence">
      <div className="about-title">An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks</div>
      <p>EdgePilot compares learned offloading and CPU allocation with deterministic policies on reproducible synthetic workloads.</p>
      <p><a href="https://github.com/yathish-ragav/edgepilot">GitHub repository <ArrowUpRight size={13} /></a></p>
    </Panel>
    <div className="split">
      <Panel title="Methodology and findings">
        <p>Policies share the same admission safety and deterministic event engine. EP-015 compares fixed destination, earliest-delivery, reference DQN and validation-selected DQN policies on paired held-out workload seeds.</p>
        <div className="table-wrap"><table><thead><tr><th>Policy</th><th>Completion</th><th>Deadline misses</th></tr></thead>
          <tbody><tr><td>Earliest delivery</td><td>98.83%</td><td>14.61%</td></tr>
            <tr><td>Optimized DQN</td><td>89.51%</td><td>23.75%</td></tr>
            <tr><td>Reference DQN</td><td>86.93%</td><td>26.61%</td></tr></tbody></table></div>
        <p className="metadata">Published EP-015 overall seed-block means. Completion uses all submissions. Deadline misses use deadline-applicable tasks.</p>
        <p><a href="https://github.com/yathish-ragav/edgepilot/blob/main/docs/development/ep-015-research-results.md">Read the EP-015 protocol and evidence <ArrowUpRight size={13} /></a></p>
      </Panel>
      <Panel title="Platform scope">
        <p>The console uses React and Plotly, with FastAPI dispatching simulations over the existing research engine and PostgreSQL storing experiment evidence.</p>
        <p>Infrastructure, directional links and energy are simulated. Stage timings use virtual seconds. Energy excludes idle draw and physical platform effects.</p>
        <h3 className="section-label">Reproducibility</h3>
        <p>Persisted runs retain the effective scenario, policy configuration and source provenance. The offline study records splits, seeds and checkpoint digests.</p>
        <h3 className="section-label">Release plan</h3>
        <p>v1.0.0 is the planned first stable simulation release. Proposed extensions include Raspberry Pi deployments, physical edge nodes, dynamic networking, real-time telemetry and intelligent orchestration.</p>
      </Panel>
    </div>
  </div>
}
