// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from '../src/App'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

function start(role: string, statuses = [200], total = 30) {
  window.history.replaceState(null, '', '/insights')
  vi.stubGlobal('fetch', async (url: string) => {
    if (url === '/api/auth/me') return Response.json({ id: 1, username: 'teste', role })
    if (url !== '/api/insights') throw new Error()
    const status = statuses.shift()
    if (status !== 200) return new Response(null, { status: status ?? 500 })
    return Response.json({
      areas: total ? [{ area: 'TI', total: 30, esforco_elevado: 11, dedicacao_exclusiva: 7 }] : [],
      projetos: total ? [{ projeto: 'Migração', total: 30, ativas: 8, participacao_pct: 100 }] : [],
      qualidade: { total, revisar: total ? 4 : 0, sem_data_final: total ? 4 : 0,
        concluidas_abaixo_100: 0, concluidas_sem_progresso: total ? 2 : 0, datas_invertidas: 0 },
      criticidade: total ? [{ criticidade: 'Crítica', total: 3 }, { criticidade: 'Não classificada', total: 5 }] : [],
    })
  })
  render(<App />)
}

it.each(['admin', 'viewer'])('mostra indicadores para %s', async role => {
  start(role)
  await screen.findByText('30', { selector: 'dd' })
  for (const value of ['8', '3', '4']) screen.getByText(value, { selector: 'dd' })
  expect(screen.getByRole('link', { name: 'Insights' }).getAttribute('aria-current')).toBe('page')
  expect(screen.getByRole('link', { name: 'Demandas' }).getAttribute('href')).toBe('/demandas')
})

it('permite tentar novamente', async () => {
  start('viewer', [500, 200])
  fireEvent.click(await screen.findByText('Tentar novamente'))
  await screen.findByText('30', { selector: 'dd' })
})

it('trata carteira vazia', async () => {
  start('viewer', [200], 0)
  await screen.findByText('Nenhuma demanda cadastrada.')
})

it('volta ao login quando a sessão expira', async () => {
  start('admin', [401])
  await waitFor(() => expect(location.pathname).toBe('/login'))
})

it('alterna a métrica por área sem alterar o total da carteira', async () => {
  start('viewer')
  const select = await screen.findByRole('combobox', { name: 'Indicador por área' })
  fireEvent.change(select, { target: { value: 'esforco_elevado' } })
  screen.getByText('11')
  fireEvent.change(select, { target: { value: 'dedicacao_exclusiva' } })
  screen.getByText('7')
  screen.getByText('30', { selector: 'dd' })
})

it('inclui as não classificadas e evita somar alertas sobrepostos', async () => {
  start('admin')
  await screen.findByText('Migração')
  screen.getByText('8 de 30 ativas')
  screen.getByText('Não classificada')
  screen.getByText('8', { selector: 'dd' })
  screen.getByText('4', { selector: 'dd' })
  screen.getByText('Conclusão sem progresso informado')
})
