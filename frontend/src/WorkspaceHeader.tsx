import { NavLink } from 'react-router'
import type { User } from './auth'
import logo from './engeconsult-logo.png'
import './insights.css'

export type PageProps = {
  user: User
  leaving: boolean
  error: string
  onLogout: () => void
  onExpired: () => void
}

export default function WorkspaceHeader({ user, leaving, onLogout }: Pick<PageProps, 'user' | 'leaving' | 'onLogout'>) {
  return (
      <header><div className="bar">
        <img src={logo} alt="Engeconsult" />
        <nav aria-label="Principal">
          <NavLink to="/demandas">Demandas</NavLink>
          <NavLink to="/insights">Insights</NavLink>
        </nav>
        <div className="profile"><strong>{user.username}</strong>
          <small>{user.role === 'admin' ? 'Administrador' : 'Visualizador'}</small>
        </div>
        <button className="secondary" onClick={onLogout} disabled={leaving}>
          {leaving ? 'Saindo…' : 'Sair'}
        </button>
      </div></header>
  )
}
