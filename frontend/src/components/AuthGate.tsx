import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { api, authStatus, type AuthStatus } from '../api'
import { Button, ErrorState, Field, Loading, inputCls } from './ui'

const AuthContext = createContext<AuthStatus | null>(null)
export const useAuth = () => useContext(AuthContext)
export async function signOut() { try { await api.post('/api/auth/logout') } finally { window.location.reload() } }

function SignIn({ hasUsers }: { hasUsers: boolean }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError('')
    try { await api.post('/api/auth/login', { email, password }); window.location.reload() }   // fresh load picks up the new session
    catch (x: any) { setError(x.message); setBusy(false) }
  }
  return (
    <main className="grid h-full place-items-center p-4">
      <form onSubmit={submit} className="glass hairline w-full max-w-sm space-y-4 rounded-2xl p-6" data-testid="sign-in">
        <div><h1 className="font-display text-[22px] font-bold tracking-tight">Flow<span className="text-signal">Pilot</span></h1><p className="mt-1 text-muted">Sign in to your workspace.</p></div>
        {!hasUsers && <p role="status" className="rounded-md border border-warn/30 bg-warn/5 px-3 py-2 text-[12.5px] text-warn">No account exists yet. An operator has to create the first admin.</p>}
        <Field label="Email"><input className={inputCls} type="email" autoComplete="username" required value={email} onChange={e => setEmail(e.target.value)} aria-label="Email" /></Field>
        <Field label="Password"><input className={inputCls} type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} aria-label="Password" /></Field>
        {error && <div role="alert" className="rounded-md border border-bad/30 bg-bad/5 px-3 py-2 text-[12.5px] text-bad">{error}</div>}
        <Button type="submit" variant="primary" busy={busy} className="w-full">Sign in</Button>
      </form>
    </main>
  )
}

/** Team mode shows the sign-in screen until there is a session. Local single-user mode passes straight through. */
export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthStatus | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const load = () => { setError(null); authStatus().then(setState).catch(setError) }
  useEffect(() => {
    load()
    const out = () => setState(s => (s && s.mode === 'users' ? { ...s, user: null } : s))
    window.addEventListener('fp-signed-out', out)
    return () => window.removeEventListener('fp-signed-out', out)
  }, [])
  if (error) return <ErrorState error={error} retry={load} />
  if (!state) return <Loading />
  if (state.mode === 'users' && !state.user) return <SignIn hasUsers={state.has_users} />
  return <AuthContext.Provider value={state}>{children}</AuthContext.Provider>
}
