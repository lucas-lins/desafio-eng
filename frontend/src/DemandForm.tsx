import { useEffect, useRef, useState, type FormEvent } from 'react'
import { efforts, impacts, statuses, urgencies, type Reference } from './demandApi'
import './demandForm.css'

type Fields = {
  project_id: number
  status: string
  area_id: number | null
  impact: string | null
  urgency: string | null
  effort: string | null
  exclusive: boolean | null
  source_priority: number | null
  estimated_days: number | null
  progress_pct: number | null
  start_date: string | null
  end_date: string | null
  objective: string | null
  requester: string | null
  assignee: string | null
  notes: string | null
}

type Detail = Fields & { id: number; source_item: string | null }
type Props = {
  target: number | 'new'
  choices: { projects: Reference[]; areas: Reference[] }
  onClose: () => void
  onSaved: () => void
  onExpired: () => void
}

function readFields(form: HTMLFormElement): Fields {
  const values = new FormData(form)
  const text = (key: keyof Fields) => String(values.get(key) ?? '').trim() || null
  const number = (key: keyof Fields) => text(key) === null ? null : Number(text(key))
  return {
    project_id: Number(text('project_id')), status: text('status') ?? '',
    area_id: number('area_id'), impact: text('impact'), urgency: text('urgency'),
    effort: text('effort'), exclusive: text('exclusive') === null ? null : text('exclusive') === 'true',
    source_priority: number('source_priority'), estimated_days: number('estimated_days'),
    progress_pct: number('progress_pct'), start_date: text('start_date'), end_date: text('end_date'),
    objective: text('objective'), requester: text('requester'), assignee: text('assignee'), notes: text('notes'),
  }
}

function options(values: readonly string[]) {
  return values.map(value => <option key={value}>{value}</option>)
}

const problems: Record<number, string> = {
  403: 'Você não tem permissão para esta operação.',
  404: 'Demanda não encontrada. Atualize a lista.',
  409: 'Houve um conflito. Confira os dados e tente novamente.',
  422: 'Confira os campos, as datas e o projeto selecionado.',
}

export default function DemandForm({ target, choices, onClose, onSaved, onExpired }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const sending = useRef(false)
  const [record, setRecord] = useState<Detail | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const creating = target === 'new'

  useEffect(() => {
    const element = dialog.current!
    element.showModal()
    const controller = new AbortController()
    async function load() {
      try {
        const response = await fetch('/api/demandas/' + target, {
          cache: 'no-store',
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
        })
        if (controller.signal.aborted) return
        if (response.status === 401) return onExpired()
        if (!response.ok) return setMessage(problems[response.status] ?? 'Não foi possível abrir a demanda.')
        const data: Detail = await response.json()
        if (data.id !== target || !('objective' in data)) throw new Error()
        if (!controller.signal.aborted) setRecord(data)
      } catch {
        if (!controller.signal.aborted) setMessage('Não foi possível abrir a demanda. Feche e tente novamente.')
      }
    }
    if (target !== 'new') void load()
    return () => { controller.abort(); element.close() }
  }, [target, onExpired])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (sending.current || (!creating && !record)) return
    const values = readFields(event.currentTarget)
    if (values.start_date && values.end_date && values.end_date < values.start_date) {
      return setMessage('A data final deve ser igual ou posterior à inicial.')
    }
    // O PATCH diferencia campos omitidos de campos que o usuário limpou.
    const keys = Object.keys(values) as (keyof Fields)[]
    const body = record ? Object.fromEntries(keys
      .filter(key => values[key] !== record[key])
      .map(key => [key, values[key]])) : values
    if (!Object.keys(body).length) return setMessage('Nenhuma alteração para salvar.')

    sending.current = true
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch(creating ? '/api/demandas' : '/api/demandas/' + target, {
        method: creating ? 'POST' : 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(15000),
      })
      if (response.status === 401) return onExpired()
      if (!response.ok) {
        if (problems[response.status]) return setMessage(problems[response.status])
        throw new Error()
      }
      onSaved()
    } catch {
      setMessage('Não foi possível confirmar a gravação. Confira a lista antes de tentar novamente.')
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  return (
    <dialog className="editor" ref={dialog} aria-labelledby="editor-title"
      onCancel={event => { event.preventDefault(); if (!sending.current) onClose() }}>
      <div className="editor-title">
        <h2 id="editor-title">{creating ? 'Nova demanda' : 'Editar demanda'}</h2>
        <button type="button" className="secondary" disabled={busy} onClick={onClose} aria-label="Fechar">×</button>
      </div>
      {!creating && !record ? (
        message ? <p role="alert">{message}</p> : <p role="status">Carregando demanda…</p>
      ) : (
        <form onSubmit={save} method="post">
          <fieldset disabled={busy}>
            <legend>Identificação</legend>
            {record?.source_item && <span className="wide">Item de origem: {record.source_item}</span>}
            <label>Projeto *<select name="project_id" required defaultValue={record?.project_id ?? ''}>
              <option value="">Selecione</option>
              {choices.projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select></label>
            <label>Status *<select name="status" required defaultValue={record?.status ?? ''}>
              <option value="">Selecione</option>{options(statuses)}
            </select></label>
            <label>Área<select name="area_id" defaultValue={record?.area_id ?? ''}>
              <option value="">Não informada</option>
              {choices.areas.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select></label>
            <label>Exclusiva<select name="exclusive" defaultValue={record?.exclusive?.toString() ?? ''}>
              <option value="">Não informado</option><option value="true">Sim</option><option value="false">Não</option>
            </select></label>
            <label className="wide">Objetivo<textarea name="objective" defaultValue={record?.objective ?? ''} /></label>
            <label>Solicitante<input name="requester" defaultValue={record?.requester ?? ''} /></label>
            <label>Responsável<input name="assignee" defaultValue={record?.assignee ?? ''} /></label>
          </fieldset>
          <fieldset disabled={busy}>
            <legend>Classificação</legend>
            <label>Impacto<select name="impact" defaultValue={record?.impact ?? ''}>
              <option value="">Não informado</option>{options(impacts)}
            </select></label>
            <label>Urgência<select name="urgency" defaultValue={record?.urgency ?? ''}>
              <option value="">Não informada</option>{options(urgencies)}
            </select></label>
            <label>Esforço<select name="effort" defaultValue={record?.effort ?? ''}>
              <option value="">Não informado</option>{options(efforts)}
            </select></label>
            <label>Prioridade<input name="source_priority" type="number" min="0" max="2147483647"
              defaultValue={record?.source_priority ?? ''} /></label>
          </fieldset>
          <fieldset disabled={busy}>
            <legend>Prazos e acompanhamento</legend>
            <label>Data inicial<input name="start_date" type="date" defaultValue={record?.start_date ?? ''} /></label>
            <label>Data final<input name="end_date" type="date" defaultValue={record?.end_date ?? ''} /></label>
            <label>Prazo estimado (dias)<input name="estimated_days" type="number" min="0" max="2147483647"
              defaultValue={record?.estimated_days ?? ''} /></label>
            <label>Progresso (%)<input name="progress_pct" type="number" min="0" max="100" step="any"
              defaultValue={record?.progress_pct ?? ''} /></label>
            <label className="wide">Observações<textarea name="notes" defaultValue={record?.notes ?? ''} /></label>
          </fieldset>
          <div className="editor-actions">
            {message && <p role="alert">{message}</p>}
            <button type="button" className="secondary" disabled={busy} onClick={onClose}>Cancelar</button>
            <button type="submit" disabled={busy}>{busy ? 'Salvando…' : 'Salvar'}</button>
          </div>
        </form>
      )}
    </dialog>
  )
}
