import logo from './engeconsult-logo.png'
import { useState, type FormEvent } from 'react'
import { InvalidLogin, login, type User } from './auth'

export default function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [visible, setVisible] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    const values = new FormData(form)
    setBusy(true)
    setError('')
    try {
      const user = await login(String(values.get('username')).trim(), String(values.get('password')))
      onLogin(user)
    } catch (reason) {
      setError(reason instanceof InvalidLogin
        ? 'Usuário ou senha inválidos.'
        : 'Não foi possível entrar. Tente novamente.')
      const password = form.querySelector<HTMLInputElement>('#password')!
      password.value = ''
      setVisible(false)
      password.focus()
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="login">
      <section className="cover" aria-label="Gestão de demandas">
        <strong className="brand">Gestão de demandas</strong>
        <svg viewBox="0 0 69 70" fill="white" aria-hidden="true"
          style={{ width: 'min(60%, 23rem, 55svh)' }}>
          <defs>
            <path id="engeconsult-stripe"
              d="M0 12A12 12 0 0 1 12 0H66A2 2 0 0 1 68 2V11A2 2 0 0 1 66 13H11C6 13 2 16 0 22Z" />
          </defs>
          <use href="#engeconsult-stripe" />
          <use href="#engeconsult-stripe" y="24" />
          <use href="#engeconsult-stripe" y="48" />
        </svg>
      </section>
      <section className="entry">
        <form onSubmit={submit} method="post">
          <img className="login-logo" src={logo} alt="Engeconsult" />
          <h1>Entrar</h1>
          <p>Acesse o painel com sua conta.</p>
          <label htmlFor="username">Usuário</label>
          <input id="username" name="username" autoComplete="username" maxLength={64} required />
          <label htmlFor="password">Senha</label>
          <div className="password">
            <input id="password" name="password" type={visible ? 'text' : 'password'}
              autoComplete="current-password" maxLength={1024} required />
            <button type="button" onClick={() => setVisible(!visible)}
              aria-label={visible ? 'Ocultar senha' : 'Mostrar senha'}>
              {visible ? 'Ocultar' : 'Mostrar'}
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <button type="submit" disabled={busy}>{busy ? 'Entrando…' : 'Entrar'}</button>
        </form>
      </section>
    </main>
  )
}
