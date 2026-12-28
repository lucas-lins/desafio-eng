export type Reference = { id: number; name: string }
export const statuses = ['Planejamento', 'Em Andamento', 'Suspenso', 'Concluído', 'Cancelado'] as const
export const impacts = ['Baixo', 'Médio', 'Alto', 'Crítico'] as const
export const urgencies = ['Baixa', 'Média', 'Alta', 'Crítica'] as const
export const efforts = ['Baixo', 'Médio', 'Alto', 'Muito Alto'] as const

type Demand = {
  id: number
  source_item: string | null
  project_name: string
  area_name: string | null
  status: typeof statuses[number]
  impact: typeof impacts[number] | null
  urgency: typeof urgencies[number] | null
  effort: typeof efforts[number] | null
  exclusive: boolean | null
  start_date: string | null
  end_date: string | null
  progress_pct: number | null
}

export type DemandPage = { items: Demand[]; total: number; page: number; page_size: number }
export class SessionExpired extends Error {}

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch('/api/' + path, {
    cache: 'no-store',
    signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
  })
  if (response.status === 401) throw new SessionExpired()
  if (!response.ok) throw new Error()
  return response.json()
}

export async function references(signal: AbortSignal) {
  const [projects, areas] = await Promise.all([
    get<Reference[]>('projetos', signal), get<Reference[]>('areas', signal),
  ])
  if (!Array.isArray(projects) || !Array.isArray(areas)) throw new Error()
  return { projects, areas }
}

export async function listDemands(filters: string, page: number, size: number, signal: AbortSignal) {
  const params = new URLSearchParams(filters)
  params.set('page', String(page))
  params.set('page_size', String(size))
  const data = await get<DemandPage>('demandas?' + params, signal)
  if (!Array.isArray(data.items) || !Number.isInteger(data.total) ||
      data.page !== page || data.page_size !== size) throw new Error()
  return data
}
