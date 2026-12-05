import { Component } from 'react'
import type { ReactNode } from 'react'

export class RenderBoundary extends Component<{ children: ReactNode; view: string }, { error: string | null }> {
  state = { error: null as string | null }
  static getDerivedStateFromError(error: unknown) { return { error: error instanceof Error ? error.message : 'Unknown rendering error' } }
  componentDidUpdate(previous: { children: ReactNode; view: string }) {
    if (this.state.error && previous.view !== this.props.view) this.setState({error: null})
  }
  render() {
    if (this.state.error) return <section className="panel" role="alert"><h2>Workspace could not render</h2><p>Existing experiments have not been changed. Reload this page or select another workspace.</p><p className="metadata">{this.state.error}</p><button className="button" onClick={()=>location.reload()}>Reload workspace</button></section>
    return this.props.children
  }
}
