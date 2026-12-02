/**
 * Panel servis katmanı testleri (Node'un yerleşik test koşucusu).
 *
 * Çalıştırma:
 *   node --experimental-strip-types --test ui/tests/api.test.ts
 *
 * Kapsam: hata mesajının yolu göstermesi, 404 sonrası `/api` önekli yedek
 * yola düşmesi ve panel/backend sürüm başlığının gönderilmesi.
 */
import assert from 'node:assert/strict'
import test from 'node:test'

type Call = { url: string; method: string; headers: Record<string, string> }

const calls: Call[] = []
let handler: (url: string, method: string) => { status: number; body: string } = () => ({
  status: 200,
  body: '{}',
})

globalThis.fetch = (async (input: string, init?: RequestInit) => {
  const url = String(input)
  const method = (init?.method ?? 'GET').toUpperCase()
  calls.push({ url, method, headers: (init?.headers ?? {}) as Record<string, string> })
  const result = handler(url, method)
  return {
    ok: result.status >= 200 && result.status < 300,
    status: result.status,
    text: async () => result.body,
  } as Response
}) as typeof fetch

const { api, ApiError } = await import('../src/services/api.ts')

function reset(next?: (url: string, method: string) => { status: number; body: string }) {
  calls.length = 0
  handler = next ?? (() => ({ status: 200, body: '{}' }))
}

test('hata mesajı yolu ve yöntemi gösterir', async () => {
  reset(() => ({ status: 404, body: JSON.stringify({ detail: 'Not Found' }) }))
  await assert.rejects(
    () => api.health(),
    (err: unknown) => {
      assert.ok(err instanceof ApiError)
      assert.match(err.message, /Not Found/)
      assert.match(err.message, /404/)
      assert.match(err.message, /GET/)
      assert.match(err.message, /\/health/)
      return true
    },
  )
})

test('düz metin gövde de okunur', async () => {
  reset(() => ({ status: 404, body: 'Not Found' }))
  await assert.rejects(
    () => api.health(),
    (err: unknown) => {
      assert.ok(err instanceof ApiError)
      assert.match(err.message, /Not Found/)
      assert.match(err.message, /404 · GET \/health/)
      return true
    },
  )
})

test('404 sonrası /api önekli yedeğe düşer', async () => {
  reset((url) =>
    url.startsWith('/api/')
      ? { status: 200, body: JSON.stringify({ ok: true }) }
      : { status: 404, body: JSON.stringify({ detail: 'Not Found' }) },
  )
  const result = await api.getBaseCV()
  assert.deepEqual(result, { ok: true })
  assert.equal(calls[0].url, '/base-cv')
  assert.equal(calls[1].url, '/api/base-cv')
})

test('sorgu dizesi yedek yolda korunur', async () => {
  reset((url) =>
    url.startsWith('/api/')
      ? { status: 200, body: '[]' }
      : { status: 404, body: JSON.stringify({ detail: 'Not Found' }) },
  )
  await api.listJobs({ limit: 10 })
  assert.equal(calls[0].url, '/jobs?limit=10')
  assert.equal(calls[1].url, '/api/jobs?limit=10')
})

test('yedeğin de 404 vermesi hâlinde ilk hata korunur', async () => {
  reset(() => ({ status: 404, body: JSON.stringify({ detail: 'Not Found' }) }))
  await assert.rejects(
    () => api.getBaseCV(),
    (err: unknown) => {
      assert.ok(err instanceof ApiError)
      assert.match(err.message, /\/base-cv/)
      return true
    },
  )
})

test('panel sürüm başlığı gönderilir', async () => {
  reset()
  await api.health()
  assert.ok(calls[0].headers['X-Panel-Build'])
})
