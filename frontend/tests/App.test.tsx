// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import App from '../src/App'

const row = {
  id: 37, source_item: '004', project_id: 1, project_name: 'Projeto piloto',
  area_id: null, area_name: null, status: 'Planejamento', progress_pct: 0,
  impact: null, urgency: null, effort: null, exclusive: false, source_priority: null,
  estimated_days: null, start_date: null, end_date: null, objective: 'Teste',
  notes: null, requester: null, assignee: null,
}

let role: 'admin' | 'viewer' | null
let total: number
let deletion: number
const writes: RequestInit[] = []
const queries: URLSearchParams[] = []

beforeEach(() => {
  window.history.replaceState(null, '', '/demandas')
  role = 'admin'
  total = 1
  deletion = 204
  writes.length = queries.length = 0
  // O jsdom não implementa a abertura e o fechamento de diálogos nativos.
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  HTMLDialogElement.prototype.close = function () { this.open = false }
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const url = new URL(path, location.origin)
    const profile = () => Response.json({ id: 1, username: 'teste', role })
    switch (url.pathname) {
      case '/api/auth/me': return role ? profile() : new Response(null, { status: 401 })
      case '/api/auth/login': role = 'viewer'; return profile()
      case '/api/auth/logout': role = null; return new Response(null, { status: 204 })
      case '/api/projetos': return Response.json([{ id: 1, name: 'Projeto piloto' }])
      case '/api/areas': return Response.json([])
    }
    if (init.method) {
      writes.push(init)
      if (init.method === 'DELETE') {
        if (url.pathname !== '/api/demandas/37') throw new Error('ID incorreto')
        if (deletion === 204 || deletion === 404) total--
        return new Response(null, { status: deletion })
      }
      return Response.json(row, { status: init.method === 'POST' ? 201 : 200 })
    }
    if (url.pathname === '/api/demandas/37') return Response.json(row)
    if (url.pathname !== '/api/demandas') throw new Error('Rota inesperada')
    queries.push(url.searchParams)
    const page = Number(url.searchParams.get('page'))
    const page_size = Number(url.searchParams.get('page_size'))
    const count = Math.max(0, Math.min(page_size, total - (page - 1) * page_size))
    const items = Array.from({ length: count }, (_, index) => ({
      ...row, id: 37 + index, source_item: index ? null : '004',
    }))
    return Response.json({ items, total, page, page_size })
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }))
const change = (element: HTMLElement, value: string) => fireEvent.change(element, { target: { value } })

async function openList() {
  render(<App />)
  await screen.findByRole('table')
}

it('protege a consulta, permite login e encerra a sessão', async () => {
  role = null
  render(<App />)
  change(await screen.findByLabelText('Usuário'), 'teste')
  change(screen.getByLabelText('Senha'), 'exemplo')
  click('Entrar')
  await screen.findByRole('table')
  click('Sair')
  await screen.findByLabelText('Usuário')
  expect(location.pathname).toBe('/login')
})

it('oculta todas as operações de escrita para viewer', async () => {
  role = 'viewer'
  await openList()
  expect(screen.queryByRole('button', { name: /Nova demanda|Editar|Excluir/ })).toBeNull()
})

it('exibe o ID de demandas importadas e manuais', async () => {
  total = 2
  await openList()
  expect(screen.getByRole('columnheader', { name: 'ID' })).toBeTruthy()
  expect(screen.getAllByRole('rowheader').map(cell => cell.textContent)).toEqual(['37', '38'])
  expect(screen.getByRole('button', { name: 'Editar demanda 38' })).toBeTruthy()
})

it('volta à primeira página ao filtrar pelo ID', async () => {
  total = 11
  await openList()
  click('Próxima')
  await screen.findByText('11–11 de 11')
  change(screen.getByLabelText('ID'), '37')
  click('Aplicar filtros')
  await waitFor(() => expect(queries.at(-1)?.get('id')).toBe('37'))
  expect(queries.at(-1)?.has('source_item')).toBe(false)
  expect(queries.at(-1)?.get('page')).toBe('1')
})

it('valida datas antes do cadastro e não envia ITEM', async () => {
  await openList()
  click('Nova demanda')
  const form = within(screen.getByRole('dialog'))
  change(form.getByLabelText(/Projeto/), '1')
  change(form.getByLabelText(/Status/), 'Planejamento')
  change(form.getByLabelText('Data inicial'), '2026-02-02')
  change(form.getByLabelText('Data final'), '2026-02-01')
  click('Salvar')
  expect(writes).toHaveLength(0)
  change(form.getByLabelText('Data final'), '2026-02-03')
  click('Salvar')
  await screen.findByText('Demanda cadastrada.')
  expect(writes[0].method).toBe('POST')
  expect(JSON.parse(String(writes[0].body))).not.toHaveProperty('source_item')
})

it('envia somente a alteração ao limpar um campo', async () => {
  await openList()
  click('Editar demanda 37')
  expect(await screen.findByText('Item de origem: 004')).toBeTruthy()
  change(screen.getByLabelText('Objetivo'), '')
  click('Salvar')
  await screen.findByText('Demanda atualizada.')
  expect(writes[0].method).toBe('PATCH')
  expect(JSON.parse(String(writes[0].body))).toEqual({ objective: null })
})

it('avisa sobre reimportação e permite cancelar sem excluir', async () => {
  await openList()
  click('Excluir demanda 37')
  expect(screen.getByText(/próxima importação/)).toBeTruthy()
  click('Cancelar')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(writes).toHaveLength(0)
})

it('exclui uma única vez e volta da última página vazia', async () => {
  total = 11
  await openList()
  click('Próxima')
  await screen.findByText('11–11 de 11')
  click('Excluir demanda 37')
  const confirm = screen.getByRole('button', { name: 'Confirmar exclusão' })
  fireEvent.click(confirm)
  fireEvent.click(confirm)
  await screen.findByText('1–10 de 10')
  expect(writes.map(w => w.method)).toEqual(['DELETE'])
  expect(queries.at(-1)?.get('page')).toBe('1')
})

it.each([403, 409, 503])('preserva o diálogo em caso de erro %i', async status => {
  deletion = status
  await openList()
  click('Excluir demanda 37')
  click('Confirmar exclusão')
  await within(screen.getByRole('dialog')).findByRole('alert')
  expect(screen.queryByText('Demanda excluída.')).toBeNull()
})

it('atualiza a lista se outra pessoa já excluiu a demanda', async () => {
  deletion = 404
  await openList()
  click('Excluir demanda 37')
  click('Confirmar exclusão')
  await screen.findByText('Nenhuma demanda encontrada.')
  expect(screen.queryByText('Demanda excluída.')).toBeNull()
})

it('volta ao login quando a sessão expira durante a exclusão', async () => {
  deletion = 401
  await openList()
  click('Excluir demanda 37')
  click('Confirmar exclusão')
  await screen.findByLabelText('Usuário')
})
