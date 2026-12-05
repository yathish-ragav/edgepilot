import { Activity, ArrowUpRight, Layers, BarChart3, BookOpen, ChevronRight, Cpu, FlaskConical, History, LayoutDashboard, Network, Play, Plus, Zap } from 'lucide-react'
import type { MouseEvent, ReactNode } from 'react'

const sections = [
  { label: 'Workspace', pages: [
    { id: 'overview', title: 'Overview', icon: LayoutDashboard, description: 'Research evidence, system architecture and recorded execution.' },
    { id: 'simulator', title: 'Simulation Lab', icon: FlaskConical, description: 'Configure a reproducible offloading experiment and inspect its outcome.' },
    { id: 'topology', title: 'Infrastructure Explorer', icon: Network, description: 'Inspect configured compute nodes and directional routes.' },
    { id: 'execution', title: 'Task Explorer', icon: Activity, description: 'Trace task execution on the simulator’s virtual clock.' },
    { id: 'replay', title: 'Replay', icon: Play, description: 'Reconstruct recorded execution at virtual-time boundaries.' },
    { id: 'history', title: 'Experiment History', icon: History, description: 'Inspect and export persisted experiments.' },
  ] },
  { label: 'Research', pages: [
    { id: 'policies', title: 'Policy Benchmarks', icon: BarChart3, description: 'Compare policies using the frozen EP-015 held-out study.' },
    { id: 'training', title: 'Training Analytics', icon: Cpu, description: 'Explore recorded DQN training and validation by learner.' },
    { id: 'energy', title: 'Energy Analysis', icon: Zap, description: 'Compare analytical energy estimates across policies and execution stages.' },
    { id: 'architecture', title: 'Architecture', icon: Layers, description: 'Explore system boundaries, execution contracts and architectural decisions.' },
    { id: 'about', title: 'Research & About', icon: BookOpen, description: 'Methodology, reproducibility and project scope.' },
  ] },
] as const

export function locationView() {
  const id = location.hash.slice(1).split('?')[0]
  return sections.some(group => group.pages.some(page => page.id === id)) ? id : 'overview'
}

const shortTitle: Record<string,string> = { overview:'Overview', simulator:'Simulation', topology:'Infrastructure', execution:'Tasks', replay:'Replay', history:'Experiments', policies:'Benchmarks', training:'Training', energy:'Energy', architecture:'Architecture', about:'About' }

function Mark() {
  return <svg className="brand-mark" viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <path d="M8 23l8-15 8 15H8Zm0 0 8-6 8 6M16 8v9" stroke="currentColor" strokeWidth="1.4" />
    <circle cx="16" cy="8" r="2.6" fill="currentColor" /><circle cx="8" cy="23" r="2.6" fill="currentColor" />
    <circle cx="24" cy="23" r="2.6" fill="currentColor" /><circle cx="16" cy="17" r="1.9" fill="currentColor" />
  </svg>
}

export function Shell({ view, connection, canRun, demo, sessionControl, children }: {
  view: string; connection: 'checking' | 'ready' | 'unavailable'; canRun: boolean; demo: boolean; sessionControl?: ReactNode; children: ReactNode
}) {
  const group = sections.find(item => item.pages.some(page => page.id === view)) ?? sections[0]
  const page = group.pages.find(item => item.id === view) ?? sections[0].pages[0]
  function skip(event: MouseEvent<HTMLAnchorElement>) {
    event.preventDefault()
    document.getElementById('main')?.focus()
  }
  return <div className="shell">
    <a className="skip-link" href="#main" onClick={skip}>Skip to content</a>
    <header className="masthead">
      <div className="masthead-inner">
        <a className="brand" href="#overview" aria-label="EdgePilot overview"><Mark /><span>EdgePilot<small>Research platform</small></span></a>
        <div className="masthead-context"><span>Research console</span><span>Simulation environment</span></div>
        <div className="top-actions"><span className={`connection ${connection}`} role="status"><i />{connection === 'ready' ? 'API ready' : connection === 'checking' ? 'Checking API' : 'API unavailable'}</span>
          <a className="repository-link" href="https://github.com/yathish-ragav/edgepilot">Repository <ArrowUpRight size={14} aria-hidden="true" /></a>
          {sessionControl}{canRun && <a className="button primary" href="#simulator"><Plus size={16} aria-hidden="true" />{demo ? 'Run Simulation' : 'New simulation'}</a>}</div>
      </div>
    </header>
    <div className="navigation-band">
      <div className="navigation-inner">
        <nav aria-label="Console navigation">
          {sections.map(section => <div className="nav-group" key={section.label}>
            <span className="nav-label">{section.label}</span>
            <div className="nav-links">{section.pages.map(({ id, title, icon: Icon }) => <a key={id} href={`#${id}`} aria-label={title} title={title} aria-current={id === view ? 'page' : undefined}>
              <Icon size={15} aria-hidden="true" /><span>{shortTitle[id]}</span>
            </a>)}</div>
          </div>)}
        </nav>
        <div className="mobile-navigation"><label htmlFor="mobile-view">Navigate to page</label>
          <select id="mobile-view" value={view} onChange={event => { location.hash = event.target.value }}>
            {sections.map(section => <optgroup key={section.label} label={section.label}>
              {section.pages.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
            </optgroup>)}
          </select>
        </div>
      </div>
    </div>
    <main className="content" id="main" tabIndex={-1} data-view={view}>
      <div className="breadcrumb"><span>{group.label}</span><ChevronRight size={13} aria-hidden="true" /><span>{page.title}</span></div>
      <header className="page-heading"><div><h1>{page.title}</h1><p>{page.description}</p></div><span className="workspace-label">Synthetic infrastructure · Virtual time</span></header>
      {children}
    </main>
    <footer className="workspace-footer"><span>EdgePilot / Research simulation platform</span><a href="#about">Methodology & limitations <ArrowUpRight size={13} aria-hidden="true" /></a></footer>
  </div>
}
