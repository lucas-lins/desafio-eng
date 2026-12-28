import { useState } from 'react'
import type { Portfolio } from './demandApi'

const metrics = {
  total: 'Todas as demandas',
  esforco_elevado: 'Esforço elevado',
  dedicacao_exclusiva: 'Dedicação exclusiva',
}
type Metric = keyof typeof metrics

function Bar({ value, max }: { value: number; max: number }) {
  return <div className="amount-track" aria-hidden="true">
    <span style={{ width: (100 * value / Math.max(max, 1)) + '%' }} />
  </div>
}

function Areas({ rows }: { rows: Portfolio['areas'] }) {
  const [metric, setMetric] = useState<Metric>('total')
  const sorted = [...rows].sort((a, b) => b[metric] - a[metric])
  const max = sorted[0]?.[metric] ?? 0
  return (
    <section aria-label="Demandas por área">
      <div className="chart-top">
        <h2>Demandas por área</h2>
        <select aria-label="Indicador por área" value={metric}
          onChange={event => setMetric(event.target.value as Metric)}>
          {Object.entries(metrics).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </div>
      <ul className="chart-bars">
        {sorted.map(row => <li key={row.area}>
          <div><span>{row.area}</span><strong>{row[metric]}</strong></div>
          <Bar value={row[metric]} max={max} />
        </li>)}
      </ul>
    </section>
  )
}

function Projects({ rows }: { rows: Portfolio['projetos'] }) {
  const max = Math.max(0, ...rows.map(row => row.ativas))
  return (
    <section className="chart-projects" aria-label="Concentração por projeto">
      <h2>Concentração por projeto</h2>
      <p>Até cinco projetos por número de demandas ativas.</p>
      <ol className="chart-bars">
        {rows.map(row => <li key={row.projeto}>
          <div><span>{row.projeto}</span><strong>{row.ativas} de {row.total} ativas</strong></div>
          <Bar value={row.ativas} max={max} />
        </li>)}
      </ol>
    </section>
  )
}

const palette = new Map([
  ['Crítica', '#bd3c56'], ['Alta', '#c97a12'], ['Média', '#354ab6'],
  ['Baixa', '#088777'], ['Não classificada', '#9ba9bd'],
])

function Severity({ rows }: { rows: Portfolio['criticidade'] }) {
  const total = rows.reduce((sum, row) => sum + row.total, 0)
  const labels = [...palette.keys()]
  const levels = [...rows].sort((a, b) => labels.indexOf(a.criticidade) - labels.indexOf(b.criticidade))
  let end = 0
  const segments = levels.map(({ criticidade, total: count }) => {
    const start = end
    end += 100 * count / Math.max(total, 1)
    return [palette.get(criticidade) ?? '#9ba9bd', start + '%', end + '%'].join(' ')
  })
  return (
    <section aria-label="Criticidade das ativas">
      <h2>Criticidade das ativas</h2>
      {!total ? <p>Nenhuma demanda ativa.</p> : <div className="severity-layout">
        <div className="severity-ring" aria-hidden="true"
          style={{ background: 'conic-gradient(' + segments.join(',') + ')' }}>
          <div>{total}<small>ativas</small></div>
        </div>
        <ul>{levels.map(row => <li key={row.criticidade}>
          <i aria-hidden="true" style={{ background: palette.get(row.criticidade) ?? '#9ba9bd' }} />
          {row.criticidade}<strong>{row.total}</strong>
        </li>)}</ul>
      </div>}
    </section>
  )
}

function Quality({ row }: { row: Portfolio['qualidade'] }) {
  const issues = [
    ['Sem data final', row.sem_data_final],
    ['Conclusão com progresso abaixo de 100%', row.concluidas_abaixo_100],
    ['Conclusão sem progresso informado', row.concluidas_sem_progresso],
    ['Data final anterior à inicial', row.datas_invertidas],
  ] as const
  return (
    <section className="chart-quality" aria-label="Qualidade dos cadastros">
      <h2>Qualidade dos cadastros</h2>
      <p>Uma demanda pode ter mais de um alerta.</p>
      <ul>{issues.map(([name, count]) => <li key={name}>
        {name}<strong className={count ? 'flagged' : ''}>{count}</strong>
      </li>)}</ul>
      <small>A ausência de data final, por si só, não indica atraso.</small>
    </section>
  )
}

export default function PortfolioCharts({ data }: { data: Portfolio }) {
  return <div className="portfolio-charts">
    <Areas rows={data.areas} />
    <Projects rows={data.projetos} />
    <Severity rows={data.criticidade} />
    <Quality row={data.qualidade} />
  </div>
}
