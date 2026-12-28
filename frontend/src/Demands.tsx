import DeleteDemand, { type Row } from './DeleteDemand'
import DemandForm from './DemandForm'
import { useEffect, useState, type FormEvent } from 'react'
import type { User } from './auth'
import {
  efforts, impacts, listDemands, references, SessionExpired, statuses, urgencies,
  type DemandPage, type Reference,
} from './demandApi'
import logo from './engeconsult-logo.png'
import './demands.css'

type Props = {
  user: User
  leaving: boolean
  error: string
  onLogout: () => void
  onExpired: () => void
}

function options(values: readonly string[]) {
  return values.map(value => <option key={value}>{value}</option>)
}

function date(value: string | null) {
  return value ? value.split('-').reverse().join('/') : '—'
}

type Actions = { edit: (id: number) => void; remove: (row: Row) => void }

function Results({ data, actions }: { data: DemandPage; actions?: Actions }) {
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Demandas encontradas">
      <table>
        <thead><tr>
          <th>Item</th><th>Projeto</th><th>Área</th><th>Status</th>
          <th>Impacto</th><th>Urgência</th><th>Data final</th><th>Progresso</th>
          {actions && <th>Ações</th>}
        </tr></thead>
        <tbody>
          {data.items.map(row => (
            <tr key={row.id}>
              <th scope="row" data-label="Item">{row.source_item ?? '—'}</th>
              <td data-label="Projeto">{row.project_name}</td>
              <td data-label="Área">{row.area_name ?? '—'}</td>
              <td data-label="Status"><span className="badge" data-status={row.status}>{row.status}</span></td>
              <td data-label="Impacto">{row.impact ?? '—'}</td><td data-label="Urgência">{row.urgency ?? '—'}</td>
              <td data-label="Data final">{date(row.end_date)}</td>
              <td data-label="Progresso">{row.progress_pct === null ? '—' : (
                <div className="progress">
                  <progress value={row.progress_pct} max={100} aria-label="Progresso" />
                  {row.progress_pct.toLocaleString('pt-BR')}%
                </div>
              )}</td>
              {actions && <td className="actions-cell">
                <div className="row-actions">
                  <button className="secondary" onClick={() => actions.edit(row.id)}
                    aria-label={'Editar demanda ' + (row.source_item ?? '#' + row.id)}>Editar</button>
                  <button className="secondary remove" onClick={() => actions.remove(row)}
                    aria-label={'Excluir demanda ' + (row.source_item ?? '#' + row.id)}>Excluir</button>
                </div>
              </td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Demands({ user, leaving, error, onLogout, onExpired }: Props) {
  const [refs, setRefs] = useState<{ projects: Reference[]; areas: Reference[] } | null>(null)
  const [query, setQuery] = useState({ filters: '', page: 1, size: 10 })
  const [data, setData] = useState<DemandPage | null>(null)
  const [failed, setFailed] = useState(false)
  const admin = user.role === 'admin'
  const [editor, setEditor] = useState<number | 'new' | null>(null)
  const [removing, setRemoving] = useState<Row | null>(null)
  const [notice, setNotice] = useState('')

  function openRemoval(row: Row) {
    setNotice('')
    setRemoving(row)
  }

  function refreshAfterRemoval(message: string) {
    setRemoving(null)
    setNotice(message)
    // A consulta ajusta a página se o último registro tiver sido removido.
    setQuery(current => ({ ...current }))
  }

  function openEditor(target: number | 'new') {
    setNotice('')
    setEditor(target)
  }

  function saved() {
    const creating = editor === 'new'
    setEditor(null)
    setNotice(creating ? 'Demanda cadastrada.' : 'Demanda atualizada.')
    // A API mostra os cadastros mais recentes na primeira página.
    setQuery(current => ({ ...current, page: creating ? 1 : current.page }))
  }

  const [more, setMore] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setFailed(false)
    setData(null)
    async function load() {
      try {
        const [choices, result] = await Promise.all([
          refs ?? references(signal),
          listDemands(query.filters, query.page, query.size, signal),
        ])
        if (signal.aborted) return
        // Outra pessoa pode ter removido o último registro da página.
        const last = Math.max(1, Math.ceil(result.total / query.size))
        if (query.page > last) {
          setQuery({ ...query, page: last })
          return
        }
        setRefs(choices)
        setData(result)
      } catch (reason) {
        if (signal.aborted) return
        if (reason instanceof SessionExpired) onExpired()
        else setFailed(true)
      }
    }
    void load()
    // Descartar respostas de filtros anteriores.
    return () => controller.abort()
  }, [query, onExpired])

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const params = new URLSearchParams()
    new FormData(event.currentTarget).forEach((value, key) => {
      if (typeof value === 'string' && value !== '') params.set(key, value)
    })
    setQuery({ ...query, filters: params.toString(), page: 1 })
  }

  const pages = data ? Math.ceil(data.total / query.size) : 0
  const first = (query.page - 1) * query.size + 1
  const advanced = ['impact', 'urgency', 'effort', 'exclusive']
    .filter(key => new URLSearchParams(query.filters).has(key)).length

  return (
    <div className="workspace">
      <header><div className="bar">
        <img src={logo} alt="Engeconsult" />
        <div className="profile"><strong>{user.username}</strong>
          <small>{user.role === 'admin' ? 'Administrador' : 'Visualizador'}</small>
        </div>
        <button className="secondary" onClick={onLogout} disabled={leaving}>
          {leaving ? 'Saindo…' : 'Sair'}
        </button>
      </div></header>
      <main>
        {error && <p role="alert">{error}</p>}
        <div className="list-title">
          <h1>Demandas</h1>
          {admin && <button disabled={!refs} onClick={() => openEditor('new')}>Nova demanda</button>}
        </div>
        {notice && <p className="notice" role="status">{notice}</p>}
        {admin && removing && (
          <DeleteDemand row={removing} onCancel={() => setRemoving(null)}
            onRefresh={refreshAfterRemoval} onExpired={onExpired} />
        )}
        {admin && editor !== null && refs && (
          <DemandForm target={editor} choices={refs} onClose={() => setEditor(null)}
            onSaved={saved} onExpired={onExpired} />
        )}
        <form className="filters" onSubmit={filter}
          onReset={() => { setMore(false); setQuery({ ...query, filters: '', page: 1 }) }}>
          <div className="fields">
            <label>Item<input name="source_item" inputMode="numeric" pattern="[0-9]+"
              title="Informe apenas números" placeholder="Nº do item" /></label>
            <label>Projeto<select name="project_id"><option value="">Todos</option>
              {refs?.projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select></label>
            <label>Área<select name="area_id"><option value="">Todas</option>
              {refs?.areas.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select></label>
            <label>Status<select name="status"><option value="">Todos</option>{options(statuses)}</select></label>
          </div>
          <div className="fields" id="advanced" hidden={!more}>
            <label>Impacto<select name="impact"><option value="">Todos</option>{options(impacts)}</select></label>
            <label>Urgência<select name="urgency"><option value="">Todas</option>{options(urgencies)}</select></label>
            <label>Esforço<select name="effort"><option value="">Todos</option>{options(efforts)}</select></label>
            <label>Exclusiva<select name="exclusive"><option value="">Todas</option>
              <option value="true">Sim</option><option value="false">Não</option>
            </select></label>
          </div>
          <div className="actions">
            <button type="button" className="link" aria-expanded={more} aria-controls="advanced"
              onClick={() => setMore(!more)}>{more ? 'Menos filtros' : 'Mais filtros'}
              {advanced > 0 && ' (' + advanced + ')'}</button>
            <button type="reset" className="secondary">Limpar</button>
            <button type="submit">Aplicar filtros</button>
          </div>
        </form>
        <section className="results" aria-label="Resultados">
          {failed ? <div className="feedback"><p role="alert">Não foi possível carregar as demandas.</p>
            <button onClick={() => setQuery({ ...query })}>Tentar novamente</button></div>
          : !data ? <p className="feedback" role="status">Carregando demandas…</p>
          : data.total === 0 ? <p className="feedback" role="status">Nenhuma demanda encontrada.</p>
          : <>
            <Results data={data} actions={admin ? { edit: openEditor, remove: openRemoval } : undefined} />
            <footer>
              <span role="status">{first}–{first + data.items.length - 1} de {data.total}</span>
              <label>Por página<select value={query.size}
                onChange={e => setQuery({ ...query, size: Number(e.target.value), page: 1 })}>
                {options(['10', '20', '50'])}
              </select></label>
              <button className="secondary" disabled={query.page === 1}
                onClick={() => setQuery({ ...query, page: query.page - 1 })}>Anterior</button>
              <span>{query.page} / {pages}</span>
              <button className="secondary" disabled={query.page >= pages}
                onClick={() => setQuery({ ...query, page: query.page + 1 })}>Próxima</button>
            </footer>
          </>}
        </section>
      </main>
    </div>
  )
}
