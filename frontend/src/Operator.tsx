import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, post } from './api'
import { Notice } from './components'

export type Session = { mode: 'trusted-local' | 'hosted'; operator: boolean; demo?: boolean }

export function Operator({ session, onSession }: { session: Session; onSession: (next: Session) => void }) {
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const password = new FormData(form).get('password')
    setPending(true)
    setError('')
    try {
      onSession(await post<Session>(session.operator ? '/session/logout' : '/session/login',
        session.operator ? {} : { password }))
    } catch (failure) {
      if (session.operator && failure instanceof ApiError && failure.status === 401) {
        onSession({ ...session, operator: false })
      } else {
        setError(failure instanceof Error ? failure.message : 'Operator session could not be updated.')
      }
    } finally {
      form.reset()
      setPending(false)
    }
  }

  return <form className="operator-form stack" onSubmit={submit}>
    {!session.operator && <label htmlFor="operator-password">Operator password
      <input id="operator-password" name="password" type="password" autoComplete="current-password" required maxLength={256} />
    </label>}
    <button className="button" disabled={pending}>{session.operator ? 'Sign out' : 'Sign in'}</button>
    {error && <Notice error>{error}</Notice>}
  </form>
}
