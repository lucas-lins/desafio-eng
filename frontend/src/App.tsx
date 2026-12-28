import Insights from './Insights'
import Demands from './Demands'
import { useCallback, useEffect, useRef, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { currentUser, logout, type User } from './auth'
import Login from './Login'

type Session = User | null | 'checking' | 'unavailable'

export default function App() {
  const [session, setSession] = useState<Session>('checking')
  const [leaving, setLeaving] = useState(false)
  const [error, setError] = useState('')
  const revision = useRef(0)

  const check = useCallback(async () => {
    const id = ++revision.current
    try {
      const user = await currentUser()
      // não deixa uma consulta antiga restaurar a sessão após o logout.
      if (id === revision.current) setSession(user)
    } catch {
      if (id === revision.current) setSession('unavailable')
    }
  }, [])

  useEffect(() => {
    void check()
    return () => { revision.current++ }
  }, [check])

  useEffect(() => {
    if (!session || typeof session === 'string' || leaving) return
    function refresh() {
      if (!document.hidden) void check()
    }
    const timer = window.setInterval(refresh, 60000)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('pageshow', refresh)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('pageshow', refresh)
    }
  }, [session, leaving, check])

  const expire = useCallback(() => {
    revision.current++
    setSession(null)
    setError('')
  }, [])

  async function signOut() {
    revision.current++
    setLeaving(true)
    setError('')
    try {
      await logout()
      setSession(null)
    } catch {
      setError('Não foi possível confirmar a saída. Tente novamente.')
    } finally {
      setLeaving(false)
    }
  }

  if (session === 'checking') return <main className="panel" role="status">Verificando sessão…</main>
  if (session === 'unavailable') return (
    <main className="panel">
      <p role="alert">Não foi possível verificar a sessão.</p>
      <button onClick={() => { setSession('checking'); void check() }}>Tentar novamente</button>
    </main>
  )

  const home = session ? '/demandas' : '/login'
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={session ? <Navigate replace to={home} /> :
          <Login onLogin={(user) => { revision.current++; setError(''); setSession(user) }} />} />
        <Route path="/demandas" element={session ? (
          <Demands key={session.id} user={session} leaving={leaving} error={error}
            onLogout={signOut} onExpired={expire} />
        ) : <Navigate replace to={home} />} />
        <Route path="/insights" element={session ? (
          <Insights key={session.id} user={session} leaving={leaving} error={error}
            onLogout={signOut} onExpired={expire} />
        ) : <Navigate replace to={home} />} />
        <Route path="*" element={<Navigate replace to={home} />} />
      </Routes>
    </BrowserRouter>
  )
}
