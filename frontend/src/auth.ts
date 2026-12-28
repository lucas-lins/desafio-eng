export type User = { id: number; username: string; role: 'admin' | 'viewer' }

function isUser(value: unknown): value is User {
  return typeof value === 'object' && value !== null
    && 'id' in value && Number.isInteger(value.id)
    && 'username' in value && typeof value.username === 'string'
    && 'role' in value && (value.role === 'admin' || value.role === 'viewer')
}

export class InvalidLogin extends Error {}

async function request(path: string, options: RequestInit = {}) {
  return fetch('/api/auth/' + path, {
    ...options,
    credentials: 'same-origin',
    cache: 'no-store',
    signal: AbortSignal.timeout(10000),
  })
}

async function profile(response: Response): Promise<User> {
  if (!response.ok) throw new Error()
  const user: unknown = await response.json()
  if (!isUser(user)) throw new Error()
  return user
}

export async function currentUser() {
  const response = await request('me')
  if (response.status === 401) return null
  return profile(response)
}

export async function login(username: string, password: string) {
  const response = await request('login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (response.status === 401 || response.status === 422) throw new InvalidLogin()
  return profile(response)
}

export async function logout() {
  const response = await request('logout', { method: 'POST' })
  if (response.status !== 204 && response.status !== 401) throw new Error()
}
