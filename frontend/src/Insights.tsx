import PortfolioCharts from './PortfolioCharts'
import { useEffect, useState } from 'react'
import WorkspaceHeader, { type PageProps } from './WorkspaceHeader'
import { getInsights, SessionExpired, type Portfolio } from './demandApi'

function Summary({ data }: { data: Portfolio }) {
  const { total, revisar } = data.qualidade
  if (!total) return <p role="status">Nenhuma demanda cadastrada.</p>
  // A view de criticidade inclui todas as ativas, mesmo as sem classificação.
  const active = data.criticidade.reduce((sum, row) => sum + row.total, 0)
  const critical = data.criticidade.find(row => row.criticidade === 'Crítica')?.total ?? 0
  return (
    <>
    <dl className="indicators">
      <div><dt>Total de demandas</dt><dd>{total}</dd></div>
      <div><dt>Ativas</dt><dd>{active}</dd></div>
      <div><dt>Ativas críticas</dt><dd>{critical}</dd></div>
      <div><dt>Cadastros a revisar</dt><dd>{revisar}</dd></div>
    </dl>
    <PortfolioCharts data={data} />
    </>
  )
}

export default function Insights({ user, leaving, error, onLogout, onExpired }: PageProps) {
  const [result, setResult] = useState<Portfolio | 'loading' | 'failed'>('loading')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    getInsights(signal).then(data => {
      if (!signal.aborted) setResult(data)
    }).catch(reason => {
      if (signal.aborted) return
      if (reason instanceof SessionExpired) onExpired()
      else setResult('failed')
    })
    return () => controller.abort()
  }, [attempt, onExpired])

  return (
    <div className="workspace">
      <WorkspaceHeader user={user} leaving={leaving} onLogout={onLogout} />
      <main>
        {error && <p role="alert">{error}</p>}
        <h1>Insights</h1>
        {result === 'loading' ? <p role="status">Carregando indicadores…</p> :
          result === 'failed' ? (
            <>
              <p role="alert">Não foi possível carregar os indicadores.</p>
              <button onClick={() => { setResult('loading'); setAttempt(n => n + 1) }}>
                Tentar novamente
              </button>
            </>
          ) : <Summary data={result} />}
      </main>
    </div>
  )
}
