import assert from 'node:assert/strict'
import test from 'node:test'
import { api, createApi } from '../src/api.js'

test('api returns null without a server address and never sends', async () => {
  let sent = 0
  const offline = createApi('', { send: async () => { sent += 1 } })
  assert.equal(offline.enabled, false)
  assert.equal(await offline.startWalk({ childId: 'c', topicId: 'joy', level: 'basic' }), null)
  assert.equal(await offline.sendTalkTurn('t1', { choiceIndex: 0 }), null)
  assert.equal(sent, 0)
  assert.equal(api.enabled, false)
})

test('api sends snake_case and returns camelCase', async () => {
  const calls = []
  const online = createApi('http://server/', { send: async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) })
    return { ok: true, json: async () => ({ reply: '고마워요.', finished: false, fallback_to_picture: true }) }
  } })
  const result = await online.sendTalkTurn('t 1', { text: '같이 놀자', inputMode: 'voice' })
  assert.deepEqual(calls[0], {
    url: 'http://server/conversations/t%201/turn',
    body: { choice_index: null, text: '같이 놀자', input_mode: 'voice' },
  })
  assert.deepEqual(result, { reply: '고마워요.', finished: false, fallbackToPicture: true })
})

test('api returns null on error status, network failure and timeout', async () => {
  const failing = createApi('http://server', { send: async () => ({ ok: false, json: async () => ({}) }) })
  assert.equal(await failing.completeWalk('w1'), null)
  const broken = createApi('http://server', { send: async () => { throw new TypeError('offline') } })
  assert.equal(await broken.completeWalk('w1'), null)
  const slow = createApi('http://server', { timeout: 10, send: (url, { signal }) => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
  }) })
  assert.equal(await slow.completeWalk('w1'), null)
})

test('account deletion sends the password again with the guardian token', async () => {
  const calls = []
  const online = createApi('http://server', { send: async (url, options) => {
    calls.push({ url, method: options.method, auth: options.headers.Authorization, body: JSON.parse(options.body) })
    return { ok: false, status: 403, json: async () => ({ detail: '비밀번호를 확인해 주세요.' }) }
  } })
  assert.deepEqual(await online.deleteAccount('tok', 'secret-pass'), { status: 403, data: null })
  assert.deepEqual(calls, [{ url: 'http://server/me', method: 'DELETE', auth: 'Bearer tok', body: { password: 'secret-pass' } }])
})

test('password reset: the email asks for a code, then the code and the new password go in snake_case', async () => {
  const calls = []
  const online = createApi('http://server', { send: async (url, options) => {
    calls.push({ url, method: options.method, auth: options.headers.Authorization, body: JSON.parse(options.body) })
    return url.endsWith('/forgot-password')
      ? { ok: false, status: 503, json: async () => ({ detail: 'no mail' }) }
      : { ok: true, status: 200, json: async () => ({ message: 'ok' }) }
  } })
  assert.deepEqual(await online.forgotPassword('p@example.com'), { status: 503, data: null })
  assert.deepEqual(await online.resetPassword('p@example.com', 'c'.repeat(43), 'new-pass-1'), { status: 200, data: { message: 'ok' } })
  assert.deepEqual(calls, [
    { url: 'http://server/auth/forgot-password', method: 'POST', auth: undefined, body: { email: 'p@example.com' } },
    { url: 'http://server/auth/reset-password', method: 'POST', auth: undefined,
      body: { email: 'p@example.com', token: 'c'.repeat(43), new_password: 'new-pass-1' } },
  ])
})
