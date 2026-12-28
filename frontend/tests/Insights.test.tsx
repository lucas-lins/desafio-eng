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
      areas: [], projetos: [], qualidade: { total, revisar: 4 * Number(Boolean(total)) },
      criticidade: total ? [{ criticidade: 'Crítica', total: 3 }, { criticidade: 'Não classificada', total: 5 }] : [],
    })
  })
  render(<App />)
}

it.each(['admin', 'viewer'])('mostra indicadores para %s', async role => {
  start(role)
  await screen.findByText('30')
  for (const value of ['8', '3', '4']) screen.getByText(value)
  expect(screen.getByRole('link', { name: 'Insights' }).getAttribute('aria-current')).toBe('page')
  expect(screen.getByRole('link', { name: 'Demandas' }).getAttribute('href')).toBe('/demandas')
})

it('permite tentar novamente', async () => {
  start('viewer', [500, 200])
  fireEvent.click(await screen.findByText('Tentar novamente'))
  await screen.findByText('30')
})

it('trata carteira vazia', async () => {
  start('viewer', [200], 0)
  await screen.findByText('Nenhuma demanda cadastrada.')
})

it('volta ao login quando a sessão expira', async () => {
  start('admin', [401])
  await waitFor(() => expect(location.pathname).toBe('/login'))
})
