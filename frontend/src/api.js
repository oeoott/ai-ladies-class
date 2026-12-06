// Every learning call resolves to null when the server is unset, slow or failing; callers keep the local data.
// Guardian calls resolve to { status, data, error }: status 0 means no server answer (network, timeout), so only
// then the screen says it cannot connect. An answer with an error status has data null and error
// { code, message } from the server's detail ({code, message} or a plain sentence; code is null for a sentence).
const TIMEOUT_MS = 5000
// The talk (start and each turn) waits longer: the AI's first answer can be slow. The server's own limit is shorter.
export const TALK_TIMEOUT_MS = 8000

const toCamel = (key) => key.replace(/_([a-z])/g, (_, letter) => letter.toUpperCase())
const toSnake = (key) => key.replace(/[A-Z]/g, (letter) => '_' + letter.toLowerCase())

function convertKeys(value, convert) {
  if (Array.isArray(value)) return value.map((item) => convertKeys(item, convert))
  if (value === null || typeof value !== 'object') return value
  return Object.fromEntries(Object.entries(value).map(([key, item]) => [convert(key), convertKeys(item, convert)]))
}

const deviceLearner = () => ({ childId: null, token: null })

// FastAPI detail: a sentence, { code, message }, or a list of field errors (422).
function errorOf(data) {
  const detail = data?.detail
  if (typeof detail === 'string') return { code: null, message: detail }
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    return { code: detail.code ?? null, message: typeof detail.message === 'string' ? detail.message : null }
  }
  return { code: null, message: null }
}

// refused(code): told when the server turns a learning record down for a reason the guardian can fix
// (401 LOGIN_REQUIRED: a server that requires consent keeps no records from a device that is not signed in;
// LOGIN_EXPIRED: the saved sign-in is no longer valid on the server, e.g. a token from before a server reset).
export function createApi(base, { send = globalThis.fetch, timeout = TIMEOUT_MS, talkTimeout = TALK_TIMEOUT_MS,
  learner = deviceLearner, refused = () => {} } = {}) {
  const root = (base ?? '').trim().replace(/\/+$/, '')

  async function call(method, path, { body, token, limit = timeout } = {}) {
    if (!root || typeof send !== 'function') return { status: 0, data: null, error: null }
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), limit)
    const headers = {}
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (token) headers.Authorization = 'Bearer ' + token
    try {
      const response = await send(root + path, {
        method,
        headers,
        ...(body !== undefined ? { body: JSON.stringify(convertKeys(body, toSnake)) } : {}),
        signal: controller.signal,
      })
      let data = null
      try {
        data = convertKeys(await response.json(), toCamel)
      } catch {
        data = null
      }
      return response.ok
        ? { status: response.status, data, error: null }
        : { status: response.status, data: null, error: errorOf(data) }
    } catch {
      return { status: 0, data: null, error: null }
    } finally {
      clearTimeout(timer)
    }
  }

  // Learning requests follow the device/profile rule (guardian.js). The learner is
  // - { childId, token }: send now
  // - null: skip and keep local
  // - a Promise while this device's records are being linked: wait, then send with what it resolves to
  //   (profile id and token when the link worked, the device id when it failed).
  const LATE = Symbol('late')
  async function whoFor(limit) {
    const value = learner()
    if (!value || typeof value.then !== 'function' || limit === undefined) return value
    let timer
    const late = new Promise((resolve) => { timer = setTimeout(() => resolve(LATE), limit) })
    try {
      return await Promise.race([value, late])
    } finally {
      clearTimeout(timer)
    }
  }

  // reply: the screen waits for the answer (talk), so waiting for the link counts toward the same timeout
  // and the request is dropped if the link is not done in time. Other calls are records nobody waits for.
  async function learn(request, { reply = false, wait = timeout } = {}) {
    const began = Date.now()
    const who = await whoFor(reply ? wait : undefined)
    if (!who || who === LATE) return null
    const { path, body = {} } = typeof request === 'function' ? request(who) : request
    if (!path) return null
    const limit = reply ? Math.max(0, wait - (Date.now() - began)) : wait
    const result = await call('POST', path, { body, token: who.token, limit })
    if (result.status === 401 && !who.token && result.error?.code === 'LOGIN_REQUIRED') refused('LOGIN_REQUIRED')
    else if (result.status === 401 && who.token) refused('LOGIN_EXPIRED', who.token)
    return result.data
  }
  const post = (path, body) => learn({ path, body })

  const id = encodeURIComponent
  const query = (params) => new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString()

  return {
    enabled: Boolean(root),
    // 공통 산책
    // Preserve status: only a confirmed missing walk (404), never offline/401/500, may be recreated.
    getWalk: async (walkId) => {
      const who = await whoFor(timeout)
      if (!who || who === LATE) return { status: 0, data: null }
      const { status, data } = await call('GET', `/walks/${id(walkId)}`, { token: who.token })
      return { status, data }
    },
    // replayStep: 놀이 골라서 다시 하기로 다시 하는 놀이 (0 감정 탐색, 1 표정 거울, 2 동화 놀이), 아니면 null
    startWalk: ({ childId, topicId, level, day, review = false, replayStep = null }) => learn((who) => (
      { path: '/walks', body: { childId: childId ?? who.childId, topicId, level, day, review,
        ...(Number.isInteger(replayStep) ? { replay: true, replayStep } : {}) } }
    )),
    stopWalk: (walkId) => post(`/walks/${id(walkId)}/stop`),
    completeWalk: (walkId) => post(`/walks/${id(walkId)}/complete`),
    // 레벨 테스트 (보내기만 하고 기다리지 않는다)
    savePlacement: ({ answers, level }) => learn((who) => (
      { path: who.childId ? `/children/${id(who.childId)}/placement` : null, body: { answers, level } }
    )),
    // 학습 1 감정 탐색
    answerEmotion: (walkId, { selected, usedHint = false }) => post(`/lessons/emotion/walks/${id(walkId)}/answer`, { selected, usedHint }),
    // 학습 2 표정 거울
    // 요약 값만 보낸다 (영상·얼굴 특징·blendshape 값은 보내지 않음, 서버도 받지 않음)
    recordMirror: (walkId, {
      mode, score = null, skipped = false, scoreVersion = null, stars = null, trackedSec = null, attempts = null,
      endReason = null,
    }) => post(`/lessons/mirror/walks/${id(walkId)}/record`, {
      mode, score, skipped, scoreVersion, stars, trackedSec, attempts, endReason,
    }),
    // 학습 3 동화·대화 (대화 시작·턴은 화면이 답을 기다린다)
    pickStoryAction: (walkId, actionIndex) => post(`/lessons/story/walks/${id(walkId)}/action`, { actionIndex }),
    // actionIndex: 화면에서 지금 고른 행동. 행동 저장(pickStoryAction)이 늦거나 실패해도 대화가 이 행동으로 시작한다
    startTalk: (walkId, { character, actionIndex, castleStage } = {}) => (
      learn({
        path: `/lessons/story/walks/${id(walkId)}/talk`,
        body: { ...(character ? { character } : {}), ...(Number.isInteger(actionIndex) ? { actionIndex } : {}),
          ...(castleStage ? { castleStage } : {}) },
      }, { reply: true, wait: talkTimeout })
    ),
    sendTalkTurn: (conversationId, { choiceIndex = null, text = null, inputMode = 'picture' }) => (
      learn({ path: `/conversations/${id(conversationId)}/turn`, body: { choiceIndex, text, inputMode } }, { reply: true, wait: talkTimeout })
    ),
    endTalk: (conversationId) => post(`/conversations/${id(conversationId)}/end`),
    // Azure Speech: 서버에 설정이 있는지, 그리고 10분짜리 토큰 (키는 서버에만). 실패하면 null → 기존 방식으로
    joyIntro: async () => (await call('GET', '/lessons/emotion/joy/intro')).data,
    speechStatus: async () => (root ? (await call('GET', '/speech/status', {})).data : null),
    // fallbackChildId: reading aloud sends only the app's own sentences, so when no learner can be used (a linked
    // device whose sign-in is gone) the token is asked for with this device's id instead of falling back to the
    // browser voice.
    speechToken: async (fallbackChildId) => {
      const data = await learn((who) => ({ path: '/speech/token', body: { childId: who.childId } }), { reply: true })
      if (data || !fallbackChildId || !root) return data
      return (await call('POST', '/speech/token', { body: { childId: fallbackChildId }, limit: timeout })).data
    },

    // 보호자 화면: 항상 보호자 토큰을 붙인다
    signup: (email, password) => call('POST', '/auth/signup', { body: { email, password } }),
    login: (email, password) => call('POST', '/auth/login', { body: { email, password } }),
    // 이메일 인증 (EMAIL_VERIFICATION_REQUIRED): 가입하면 토큰 대신 { email, verificationRequired }가 오고,
    // 인증 전 로그인은 403. 인증은 이메일·비밀번호·6자리 코드로 하고, 토큰은 그다음 로그인에서 받는다.
    verifyEmail: (email, password, token) => call('POST', '/auth/verify-email', { body: { email, password, token } }),
    resendVerification: (email, password) => call('POST', '/auth/resend-verification', { body: { email, password } }),
    // 보호자 개인정보 동의: { version, accepted, acceptedAt, required }
    consent: (token) => call('GET', '/auth/consent', { token }),
    // items: 가입 동의 화면의 항목별 동의 { privacy, guardian, camera, azure_speech } (없으면 전체 동의 한 줄)
    acceptConsent: (token, version, items) => call('POST', '/auth/consent', {
      body: items ? { version, accepted: true, items } : { version, accepted: true }, token,
    }),
    withdrawConsent: (token) => call('POST', '/auth/consent/withdraw', { body: { confirm: true }, token }),
    consentHistory: (token) => call('GET', '/auth/consent/history?limit=50', { token }),
    // 아이별 카메라·마이크·음성 인식 동의. *Eligible = 동의 + 학습 설정(cameraEnabled 등)까지 켜진 상태.
    mediaConsent: (token, childId) => call('GET', `/children/${id(childId)}/consent/media`, { token }),
    setMediaConsent: (token, childId, scope, { version, accepted }) => (
      call('PUT', `/children/${id(childId)}/consent/media/${id(scope)}`, { body: { version, accepted }, token })
    ),
    mediaHistory: (token, childId) => call('GET', `/children/${id(childId)}/consent/media/history?limit=50`, { token }),
    // 학습 설정: { childId, settings: { voiceProvider, cameraEnabled, microphoneEnabled, ... } }. 보내는 값만 바뀐다.
    childSettings: (token, childId) => call('GET', `/children/${id(childId)}/settings`, { token }),
    patchChildSettings: (token, childId, patch) => call('PATCH', `/children/${id(childId)}/settings`, { body: patch, token }),
    // 비밀번호 재설정: 메일로 코드를 받고(서버에 메일 설정이 없으면 503), 코드와 새 비밀번호를 보낸다(틀리면 400).
    forgotPassword: (email) => call('POST', '/auth/forgot-password', { body: { email } }),
    resetPassword: (email, token, newPassword) => (
      call('POST', '/auth/reset-password', { body: { email, token, newPassword } })
    ),
    me: (token) => call('GET', '/me', { token }),
    listChildren: (token) => call('GET', '/children', { token }),
    createChild: (token, { nickname, character }) => call('POST', '/children', { body: { nickname, character }, token }),
    // 숲 친구 꾸미기 완료 → 아이 별명·캐릭터 (보내기만 한다)
    updateChild: (token, childId, { nickname, character }) => (
      call('PATCH', `/children/${id(childId)}`, { body: { nickname, character }, token })
    ),
    // 탈퇴: 비밀번호를 다시 보내 확인한다. 틀리면 403
    deleteAccount: (token, password) => call('DELETE', '/me', { body: { password }, token }),
    linkDevice: (token, childId, deviceChildId) => (
      call('POST', `/children/${id(childId)}/link-device`, { body: { deviceChildId }, token })
    ),
    report: (token, childId, { from, to } = {}) => (
      call('GET', `/children/${id(childId)}/report?${query({ from, to })}`, { token })
    ),
    // Walks per month for the last `months` months ending at `to` ("2026-11"): data.months [{month, walks}]
    monthly: (token, childId, { to, months = 6 } = {}) => (
      call('GET', `/children/${id(childId)}/report/monthly?${query({ to, months })}`, { token })
    ),
  }
}

let learnerSource = deviceLearner
let refusedListener = () => {}
const apiUrl = import.meta.env?.VITE_API_URL || (import.meta.env?.DEV ? 'http://localhost:8000' : '')
export const api = createApi(apiUrl, {
  learner: () => learnerSource(),
  refused: (code, token) => refusedListener(code, token),
})

// App listens once, to show the guardian (never the child) that signing in keeps the records.
export function onRefused(listener) {
  refusedListener = listener
}

// App sets this once so learning calls pick the device or profile id (guardian.js).
export function setLearner(source) {
  learnerSource = source
}
