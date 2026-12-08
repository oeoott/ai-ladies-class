import assert from 'node:assert/strict'
import test from 'node:test'
import { TALK_TIMEOUT_MS, api, createApi } from '../src/api.js'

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
  assert.deepEqual(await online.deleteAccount('tok', 'secret-pass'), { status: 403, data: null, error: { code: null, message: '비밀번호를 확인해 주세요.' } })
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
  assert.deepEqual(await online.forgotPassword('p@example.com'), { status: 503, data: null, error: { code: null, message: 'no mail' } })
  assert.deepEqual(await online.resetPassword('p@example.com', 'c'.repeat(43), 'new-pass-1'), { status: 200, data: { message: 'ok' }, error: null })
  assert.deepEqual(calls, [
    { url: 'http://server/auth/forgot-password', method: 'POST', auth: undefined, body: { email: 'p@example.com' } },
    { url: 'http://server/auth/reset-password', method: 'POST', auth: undefined,
      body: { email: 'p@example.com', token: 'c'.repeat(43), new_password: 'new-pass-1' } },
  ])
})

test('guardian calls: no answer is status 0, a server answer keeps its code and message', async () => {
  const answer = (status, body) => createApi('http://server', { send: async () => ({ ok: status < 400, status, json: async () => body }) })
  assert.deepEqual(await createApi('http://server', { send: async () => { throw new TypeError('offline') } }).me('t'),
    { status: 0, data: null, error: null })
  assert.deepEqual(await answer(403, { detail: { code: 'GENERAL_CONSENT_REQUIRED', message: '먼저 동의해 주세요.' } }).me('t'),
    { status: 403, data: null, error: { code: 'GENERAL_CONSENT_REQUIRED', message: '먼저 동의해 주세요.' } })
  assert.deepEqual(await answer(422, { detail: [{ loc: ['body', 'email'] }] }).me('t'),
    { status: 422, data: null, error: { code: null, message: null } })
  // Learning calls still give null on any failure.
  assert.equal(await answer(403, { detail: 'no' }).completeWalk('walk-1'), null)
})

test('email verification: the code goes with the email and password, resend with both', async () => {
  const calls = []
  const online = createApi('http://server', { send: async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) })
    return { ok: true, status: 200, json: async () => ({ message: 'ok' }) }
  } })
  await online.verifyEmail('p@example.com', 'secret-pass', '123456')
  await online.resendVerification('p@example.com', 'secret-pass')
  assert.deepEqual(calls, [
    { url: 'http://server/auth/verify-email', body: { email: 'p@example.com', password: 'secret-pass', token: '123456' } },
    { url: 'http://server/auth/resend-verification', body: { email: 'p@example.com', password: 'secret-pass' } },
  ])
})

test('a learning record refused until a guardian signs in is reported once per call, still null for the screen', async () => {
  const refused = []
  const answer = (status, detail, learner) => createApi('http://server', {
    learner, refused: (code) => refused.push(code),
    send: async () => ({ ok: false, status, json: async () => ({ detail }) }),
  })
  const device = () => ({ childId: 'device-1', token: null })
  assert.equal(await answer(401, { code: 'LOGIN_REQUIRED', message: '보호자 로그인이 필요해요.' }, device).completeWalk('w1'), null)
  assert.deepEqual(refused, ['LOGIN_REQUIRED'])
  // Other refusals are not reported; a signed-in request whose token no longer works is LOGIN_EXPIRED.
  await answer(403, { code: 'CAMERA_CONSENT_REQUIRED', message: 'x' }, device).completeWalk('w1')
  assert.deepEqual(refused, ['LOGIN_REQUIRED'])
  assert.equal(await answer(401, '다시 로그인해 주세요.', () => ({ childId: 'c1', token: 't' })).completeWalk('w1'), null)
  assert.deepEqual(refused, ['LOGIN_REQUIRED', 'LOGIN_EXPIRED'])
})

test('walk lookup keeps missing, forbidden and offline distinct and uses the current learner token', async () => {
  for (const status of [200, 401, 404, 500]) {
    const seen = []
    const online = createApi('http://server', { learner: () => ({ childId: 'c', token: 'current' }), send: async (url, options) => {
      seen.push({ url, method: options.method, auth: options.headers.Authorization })
      return { ok: status === 200, status, json: async () => ({ id: 'w1', topic_id: 'joy' }) }
    } })
    assert.deepEqual(await online.getWalk('w 1'), { status, data: status === 200 ? { id: 'w1', topicId: 'joy' } : null })
    assert.deepEqual(seen, [{ url: 'http://server/walks/w%201', method: 'GET', auth: 'Bearer current' }])
  }
  assert.deepEqual(await createApi('').getWalk('w1'), { status: 0, data: null })
})


test('a replayed play is its own walk, marked replay with its play; the talk waits 8 seconds', async () => {
  const sent = []
  const online = createApi('http://server', { send: async (url, options) => {
    sent.push(JSON.parse(options.body))
    return { ok: true, status: 200, json: async () => ({ id: 'w1' }) }
  } })
  await online.startWalk({ childId: 'device-1', topicId: 'joy', level: 'basic', day: '2026-12-04', replayStep: 2 })
  await online.startWalk({ childId: 'device-1', topicId: 'joy', level: 'basic', day: '2026-12-04' })
  assert.deepEqual(sent[0], { child_id: 'device-1', topic_id: 'joy', level: 'basic', day: '2026-12-04', review: false, replay: true, replay_step: 2 })
  assert.equal('replay' in sent[1], false)
  assert.equal(TALK_TIMEOUT_MS, 8000)
})
