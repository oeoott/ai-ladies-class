// 개인정보·권한 on a server that requires consent (PRIVACY_CONSENT_REQUIRED). The e2e server runs with it off, so
// the guardian is seeded as signed in and the consent, media consent, settings and report routes answer the
// way the server does with it on (backend/app/routers/auth.py, children.py). Screen flow only.
import { expect, test } from '@playwright/test'
import { BACKEND, ONLINE } from './ports.js'
import { DEVICE_KEY, GUARDIAN_KEY, PIN, STORAGE_KEY, newDeviceId, prepare, seedSession, tales, today } from './helpers.js'

const CHILD = 'child-e2e'
// The guardian menu on a seeded device: the PIN is made on the first open.
async function openMenu(page) {
  await page.getByRole('button', { name: '보호자', exact: true }).click()
  const gate = page.getByRole('dialog', { name: '보호자 비밀번호' })
  await gate.getByLabel('새 비밀번호 (숫자 4자리)').fill(PIN)
  await gate.getByLabel('비밀번호 한 번 더').fill(PIN)
  await gate.getByRole('button', { name: '비밀번호 저장' }).click()
  await expect(page.getByRole('dialog', { name: '보호자 설정' })).toBeVisible()
}
const json = (route, status, body) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })

// A signed-in guardian whose device is linked to CHILD, on a server that requires consent (agreed).
async function signedIn(page, { required = true, device = newDeviceId() } = {}) {
  // The e2e server does not know the seeded token: what the routes below do not answer would come back 401 and the
  // app would forget the sign-in (LOGIN_EXPIRED). Here those answers stand for a server that is not reachable.
  await page.route(`${BACKEND}/**`, async (route) => {
    const response = await route.fetch()
    if (response.status() === 401) return route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })
    return route.fulfill({ response })
  })
  await page.addInitScript(({ key, value, deviceKey, device }) => {
    if (localStorage.getItem(key)) return
    localStorage.setItem(key, value)
    localStorage.setItem(deviceKey, device)
  }, {
    key: GUARDIAN_KEY, deviceKey: DEVICE_KEY, device,
    value: JSON.stringify({ token: 'e2e-token', email: 'parent@example.com', profileId: CHILD, profileName: '라온',
      linkedDevice: device, consent: { required, accepted: true, version: 'draft-v1' } }),
  })
  return device
}

// The server's answers with consent required. media: this child's consent and settings, changed by the switches.
async function server(page, { camera = false, microphone = false, provider = 'device' } = {}) {
  const state = { general: true, camera, microphone, azure_speech: false, cameraEnabled: camera, microphoneEnabled: microphone,
    puts: [], patches: [], withdrawn: 0 }
  const media = () => ({
    child_id: CHILD, version: 'draft-media-v1', general_accepted: state.general,
    camera: state.camera, microphone: state.microphone, azure_speech: state.azure_speech,
    camera_eligible: state.general && state.camera && state.cameraEnabled,
    microphone_eligible: state.general && state.microphone && state.microphoneEnabled,
    azure_speech_eligible: false,
  })
  await page.route('**/auth/consent', (route) => json(route, 200, { version: 'draft-v1', accepted: state.general, accepted_at: null, required: true }))
  await page.route('**/auth/consent/withdraw', (route) => {
    state.withdrawn += 1
    state.general = false
    return json(route, 200, { version: 'draft-v1', accepted: false, accepted_at: null, required: true })
  })
  await page.route('**/auth/consent/history**', (route) => json(route, 200, { total: 1, items: [
    { version: 'draft-v1', accepted: true, accepted_at: '2026-12-01T01:00:00+00:00', withdrawn_at: null },
  ] }))
  await page.route(`**/children/${CHILD}/consent/media`, (route) => json(route, 200, media()))
  await page.route(`**/children/${CHILD}/consent/media/history**`, (route) => json(route, 200, { child_id: CHILD, total: 1, items: [
    { version: 'draft-media-v1', scope: 'camera', accepted: false, recorded_at: '2026-12-02T01:00:00+00:00' },
  ] }))
  await page.route(`**/children/${CHILD}/consent/media/*`, (route) => {
    if (route.request().method() !== 'PUT') return route.fallback() // history
    const scope = route.request().url().split('/').pop()
    const body = route.request().postDataJSON()
    state.puts.push({ scope, ...body })
    state[scope] = body.accepted
    return json(route, 200, media())
  })
  await page.route(`**/children/${CHILD}/settings`, (route) => {
    if (route.request().method() === 'PATCH') {
      const body = route.request().postDataJSON()
      state.patches.push(body)
      if ('camera_enabled' in body) state.cameraEnabled = body.camera_enabled
      if ('microphone_enabled' in body) state.microphoneEnabled = body.microphone_enabled
    }
    return json(route, 200, { child_id: CHILD, settings: { voice_provider: provider, camera_enabled: state.cameraEnabled,
      microphone_enabled: state.microphoneEnabled, reduced_motion: false } })
  })
  await page.route(`**/children/${CHILD}/report**`, (route) => json(route, 200, {
    from_day: today(), to_day: today(), walks: { completed: 0, reviews: 0 }, sticker_days: [], emotion: [],
    story: { conversations: 0, turns: 0, voice_turns: 0, voice_ratio: null },
  }))
  return state
}

// The mirror step (step 1) of a walk on this device.
async function seedMirror(page, topicId = 'joy') {
  const session = {
    version: 1, day: today(), topicId, reviewTopicId: null, reviewReturn: null, page: 'lesson',
    friendId: 'lion', cardPortrait: 'boy', friendCharm: null, friendHeadwear: null, friendNickname: '',
    onboarded: true, level: 'basic', step: 1, placement: null, activity: { step: 1, topic: topicId },
    retestReturn: null, walkId: null, records: [],
  }
  await page.addInitScript(({ key, value }) => {
    if (!localStorage.getItem(key)) localStorage.setItem(key, value)
  }, { key: STORAGE_KEY, value: JSON.stringify(session) })
}

for (const [allowed, title] of [[false, '꺼져 있으면 카메라·말하기 없이'], [true, '켜져 있으면 지금처럼 카메라·말하기와 함께']]) {
  test(`아이 화면: 미디어 동의가 ${title} 진행하고, 아이에게는 동의 문구가 없다`, async ({ page }) => {
    await signedIn(page)
    await server(page, { camera: allowed, microphone: allowed })
    await seedMirror(page)
    await prepare(page)
    await page.goto(ONLINE)
    await page.getByRole('button', { name: '산책 이어가기' }).click()
    await expect(page.getByRole('heading', { name: '표정을 따라 해 봐요' })).toBeVisible()
    await expect(page.getByRole('button', { name: '카메라로 내 모습 보기' })).toHaveCount(allowed ? 1 : 0)
    await expect(page.getByRole('button', { name: '표정 연습 마쳤어요' })).toBeEnabled()
    await expect(page.locator('main')).not.toContainText('동의')
  })

  test(`동화 대화: 마이크 동의가 ${allowed ? '켜져 있으면 말로 답하기가 있고' : '꺼져 있으면 그림(보기)만으로 답하고'}, 동의 문구는 없다`, async ({ page }) => {
    await signedIn(page)
    await server(page, { camera: allowed, microphone: allowed })
    await seedSession(page, { topicId: 'joy', activity: { phase: 'question', branch: 0 } })
    await prepare(page)
    await page.goto(ONLINE)
    await page.getByRole('button', { name: '산책 이어가기' }).click()
    await expect(page.getByRole('button', { name: tales.joy.talk.choices[0] })).toBeVisible()
    await expect(page.getByRole('button', { name: '말로 답하기' })).toHaveCount(allowed ? 1 : 0)
    await expect(page.locator('main')).not.toContainText('동의')
  })
}

for (const [camera, microphone, line] of [
  [true, false, '마이크 동의가 꺼져 있어 일부 기록이 저장되지 않아요.'],
  [false, true, '카메라 동의가 꺼져 있어 일부 기록이 저장되지 않아요.'],
  [true, true, null],
]) {
  test(`대시보드 동의 안내: 카메라 ${camera ? '켬' : '끔'} · 마이크 ${microphone ? '켬' : '끔'}이면 ${line ? '꺼진 것만 적는다' : '숨긴다'}`, async ({ page }) => {
    await signedIn(page)
    await server(page, { camera, microphone })
    await seedMirror(page)
    await prepare(page)
    await page.goto(ONLINE)
    await page.getByRole('button', { name: '산책 이어가기' }).click()
    await openMenu(page)
    await page.getByRole('dialog', { name: '보호자 설정' }).getByRole('button', { name: /학습 대시보드/ }).click()
    const dashboard = page.getByRole('dialog', { name: '학습 대시보드' })
    await expect(dashboard.getByText('이 기간에는 기록이 없어요.')).toBeVisible()
    if (line) await expect(dashboard.locator('.dashboard-media')).toHaveText(line)
    else await expect(dashboard.locator('.dashboard-media')).toHaveCount(0)
  })
}

test('설정의 "이번 주 N번": 로그인하면 대시보드와 같은 서버 값(기기 기록이 없어도)', async ({ page }) => {
  await signedIn(page, { required: false })
  await page.route('**/auth/consent', (route) => json(route, 200, { version: 'draft-v1', accepted: false, accepted_at: null, required: false }))
  await page.route(`**/children/${CHILD}/report**`, (route) => json(route, 200, {
    from_day: today(), to_day: today(), walks: { completed: 3, reviews: 0 }, sticker_days: [today()], emotion: [],
    story: { conversations: 0, turns: 0, voice_turns: 0, voice_ratio: null },
  }))
  await seedMirror(page) // no stickers on this device
  await prepare(page)
  await page.goto(ONLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await openMenu(page)
  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  await expect(settings.getByRole('button', { name: /학습 대시보드/ })).toContainText('이번 주 3번')
  await expect(settings.getByRole('button', { name: /스티커판/ })).toContainText('아직 없어요')
  await settings.getByRole('button', { name: /학습 대시보드/ }).click()
  await expect(page.getByRole('dialog', { name: '학습 대시보드' }).locator('.dashboard-line').first()).toHaveText('이번 주 3번 산책했어요')
})

test('설정값이 꺼진 서버(required false)에서는 아이 화면도 보호자 설정도 지금과 같다', async ({ page }) => {
  await signedIn(page, { required: false })
  await page.route('**/auth/consent', (route) => json(route, 200, { version: 'draft-v1', accepted: false, accepted_at: null, required: false }))
  await seedMirror(page)
  await prepare(page)
  await page.goto(ONLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await expect(page.getByRole('button', { name: '카메라로 내 모습 보기' })).toBeVisible()
  await openMenu(page)
  await expect(page.getByRole('button', { name: /개인정보·권한/ })).toHaveCount(0)
})

test('개인정보·권한: 스위치로 켜고 끄고, 동의 기록을 보고, 철회는 확인을 한 번 더 받는다', async ({ page }) => {
  await signedIn(page)
  const state = await server(page)
  await prepare(page)
  await seedMirror(page)
  await page.goto(ONLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await openMenu(page)

  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  const tile = settings.getByRole('button', { name: /개인정보·권한/ })
  await expect(tile).toContainText('카메라 꺼짐 · 마이크 꺼짐')

  // Dashboard: one line that some records are not saved.
  await settings.getByRole('button', { name: /학습 대시보드/ }).click()
  const dashboard = page.getByRole('dialog', { name: '학습 대시보드' })
  await expect(dashboard.locator('.dashboard-media')).toHaveText('카메라·마이크 동의가 꺼져 있어 일부 기록이 저장되지 않아요.')
  await dashboard.getByRole('button', { name: '뒤로 가기' }).click()

  await tile.click()
  const privacy = page.getByRole('dialog', { name: '개인정보·권한' })
  const camera = privacy.getByRole('switch', { name: '카메라' })
  const microphone = privacy.getByRole('switch', { name: '마이크' })
  await expect(camera).toHaveAttribute('aria-checked', 'false')
  await expect(microphone).toHaveAttribute('aria-checked', 'false')
  await expect(privacy.getByRole('switch', { name: '음성 인식' })).toHaveCount(0) // voice provider is the device's
  await expect(privacy).toContainText('영상은 기기 밖으로 보내지 않아요.')

  await camera.click()
  await expect(camera).toHaveAttribute('aria-checked', 'true')
  expect(state.puts).toEqual([{ scope: 'camera', version: 'draft-media-v1', accepted: true }])
  expect(state.patches).toEqual([{ camera_enabled: true }]) // never the voice provider
  await microphone.click()
  await expect(microphone).toHaveAttribute('aria-checked', 'true')
  await microphone.click()
  await expect(microphone).toHaveAttribute('aria-checked', 'false')
  expect(state.patches).toEqual([{ camera_enabled: true }, { microphone_enabled: true }, { microphone_enabled: false }])

  // 동의 기록: guardian consent and this child's camera/microphone, newest first.
  await privacy.getByRole('button', { name: '동의 기록 보기' }).click()
  const history = page.getByRole('dialog', { name: '동의 기록' })
  const rows = history.getByRole('list', { name: '동의 기록' }).getByRole('listitem')
  await expect(rows).toHaveCount(2)
  await expect(rows.nth(0)).toContainText('카메라')
  await expect(rows.nth(0)).toContainText('끔') // camera, microphone: 켬/끔
  await expect(rows.nth(1)).toContainText('동의') // only the guardian consent: 동의/철회
  await expect(rows.nth(1)).toContainText('개인정보 수집·이용')
  await history.getByRole('button', { name: '뒤로 가기' }).click()

  // 개인정보 동의 철회: apart from the other buttons, then a confirmation that says what happens.
  const withdrawLink = privacy.getByRole('button', { name: '개인정보 동의 철회' })
  await expect(withdrawLink).toHaveClass('forest-panel-link')
  const [historyButton, line] = await Promise.all([privacy.getByRole('button', { name: '동의 기록 보기' }).boundingBox(),
    privacy.locator('.forest-account-delete').boundingBox()])
  expect(line.y - (historyButton.y + historyButton.height)).toBeGreaterThanOrEqual(24)
  await withdrawLink.click()
  const confirm = page.getByRole('dialog', { name: '개인정보 동의 철회' })
  await expect(confirm).toContainText('카메라·마이크·음성 인식 동의도 모두 꺼져요.')
  await expect(confirm).toContainText('학습 리포트 메일이 멈춰요.')
  await confirm.getByRole('button', { name: '취소' }).click()
  await expect(privacy).toBeVisible()
  expect(state.withdrawn).toBe(0)

  await withdrawLink.click()
  await confirm.getByRole('button', { name: '동의 철회하기' }).click()
  await expect(confirm.getByRole('status')).toHaveText('개인정보 동의를 철회했어요.')
  expect(state.withdrawn).toBe(1)
  await confirm.getByRole('button', { name: '뒤로 가기' }).click()
  await expect(privacy.getByRole('button', { name: '동의하러 가기' })).toBeVisible()
})
