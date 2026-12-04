// Screenshots for reviewing a change (tagged @shots: `npm run e2e` leaves them out, `npm run e2e:shots` runs them):
// - every lesson 3 scene of every tale (pages 1-3, the scene, choosing, then each action's result and talk),
//   landscape and portrait, server off: story/<A-joy…>/<scene>-<orientation>.png
// - the guardian menu, landscape, server on with a few walks: guardian/<menu>.png
// Run only these:   npm run e2e:shots -- scene-shots            (story only: add -g 동화)
// Only some scenes: SHOTS_ONLY='{"sad":"*","joy":["06"]}' — per tale, "*" or the scene numbers to take.
// Saved outside the repository, in screenshots-final next to the project folder, in a folder named by SHOTS_OUT
// (default current), so a set before and after a change can be compared: SHOTS_OUT=fixed npm run e2e:shots -- …
import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'
import { BACKEND, OFFLINE, ONLINE } from './ports.js'
import { DEVICE_KEY, STORAGE_KEY, boxOverlap, emotions, onboard, openGuardian, prepare, seedSession, taleBoxes, toPicture, today,
  topicIds } from './helpers.js'

const folder = fileURLToPath(new URL(`../../../screenshots-final/${process.env.SHOTS_OUT || 'current'}/`, import.meta.url))

const SCENES = [
  ['01-1장', { phase: 'book', bookPage: 0 }],
  ['02-2장', { phase: 'book', bookPage: 1 }],
  ['03-3장', { phase: 'book', bookPage: 2 }],
  ['04-상황', { phase: 'situation' }],
  ['05-행동고르기', { phase: 'act' }],
  ...[0, 1].flatMap((branch) => {
    const n = 6 + branch * 5
    const at = (i, name) => String(n + i).padStart(2, '0') + '-' + name + (branch + 1)
    return [
      [at(0, '결과'), { phase: 'consequence', branch }],
      [at(1, '대화질문'), { phase: 'question', branch }],
      [at(2, '친구답'), { phase: 'reply', branch, choice: 0 }],
      [at(3, '조금더'), { phase: 'extra', branch, choice: 0 }],
      [at(4, '마무리'), { phase: 'ending', branch, choice: 0, extraChoice: 0 }],
    ]
  }),
  // The ending after the other '조금 더' choice, for each action.
  ['16-마무리1-다른말', { phase: 'ending', branch: 0, choice: 0, extraChoice: 1 }],
  ['17-마무리2-다른말', { phase: 'ending', branch: 1, choice: 0, extraChoice: 1 }],
]
const only = process.env.SHOTS_ONLY ? JSON.parse(process.env.SHOTS_ONLY) : null
const wanted = (topicId, name) => !only || only[topicId] === '*' || (only[topicId] || []).includes(name.slice(0, 2))

async function settle(page) {
  await page.evaluate(() => document.fonts.ready)
  await page.waitForFunction(() => [...document.images].every((image) => image.complete && image.naturalWidth > 0))
  await page.waitForTimeout(400)
}

for (const [index, topicId] of topicIds.entries()) {
  const letter = String.fromCharCode(65 + index)
  test(`동화 ${letter} ${topicId} 장면 @shots`, async ({ browser }, info) => {
    test.skip(Boolean(only) && !only[topicId])
    test.setTimeout(300_000)
    for (const [name, activity] of SCENES.filter(([name]) => wanted(topicId, name))) {
      const context = await browser.newContext({ ...info.project.use })
      const page = await context.newPage()
      await seedSession(page, { topicId, activity })
      await prepare(page)
      await page.goto(OFFLINE)
      await page.getByRole('button', { name: '산책 이어가기' }).click()
      await expect(page.locator('.tale-diorama')).toBeVisible()
      await settle(page)
      await page.screenshot({ path: `${folder}story/${letter}-${topicId}/${name}-${info.project.name}.png` })
      await context.close()
    }
  })
}

// Every scene of every tale at several screen sizes (SHOTS_SIZES='1180x820,932x430', landscape project only):
// <SHOTS_OUT>/<size>/<A-joy…>/<scene>.png, and measure.json there: where each prop's and the friend's feet
// fall in the tale picture's own pixels, and how much of each the card covers.
const sizes = (process.env.SHOTS_SIZES || '').split(',').filter(Boolean).map((s) => s.split('x').map(Number))
test('동화 크기별 장면 @shots', async ({ browser }, info) => {
  test.skip(!sizes.length || info.project.name !== 'landscape')
  test.setTimeout(3_600_000)
  for (const [width, height] of sizes) {
    const measure = {}
    for (const [index, topicId] of topicIds.entries()) {
      const letter = String.fromCharCode(65 + index)
      for (const [name, activity] of SCENES.filter(([name]) => wanted(topicId, name))) {
        const context = await browser.newContext({ ...info.project.use, viewport: { width, height } })
        const page = await context.newPage()
        await seedSession(page, { topicId, activity })
        await prepare(page)
        await page.goto(OFFLINE)
        await page.getByRole('button', { name: '산책 이어가기' }).click()
        await expect(page.locator('.tale-diorama')).toBeVisible()
        await settle(page)
        await page.screenshot({ path: `${folder}${width}x${height}/${letter}-${topicId}/${name}.png` })
        const boxes = await taleBoxes(page)
        const feet = await toPicture(page, boxes.items.map((b) => [b.x + b.width / 2, b.y + b.height]))
        const overflow = await page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight)
        measure[`${topicId}/${name}`] = {
          overflow,
          items: boxes.items.map((b, i) => ({
            name: b.name,
            feet: feet[i].map(Math.round),
            height: Math.round(b.height),
            covered: Math.round((boxOverlap(b, boxes.card) / (b.width * b.height || 1)) * 100),
            offscreen: b.x < 0 || b.y < 0 || b.x + b.width > width || b.y + b.height > height,
          })),
        }
        await context.close()
      }
    }
    writeFileSync(`${folder}${width}x${height}/measure.json`, JSON.stringify(measure, null, 1))
  }
})

const daysAgo = (n) => {
  const d = new Date(today() + 'T12:00:00')
  d.setDate(d.getDate() - n)
  return d.toISOString().slice(0, 10)
}

test('보호자 메뉴 @shots', async ({ page, request }, info) => {
  test.skip(info.project.name !== 'landscape')
  test.setTimeout(180_000)
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email: `shots-${Date.now()}@example.com` })
  // Walks on the server (dashboard) and stickers on the device (sticker board, report).
  const device = await page.evaluate((key) => localStorage.getItem(key), DEVICE_KEY)
  const past = [1, 3, 9, 16, 33, 40]
  for (const [i, n] of past.entries()) {
    const topicId = topicIds[i % topicIds.length]
    const walk = await (await request.post(BACKEND + '/walks', {
      data: { child_id: device, topic_id: topicId, level: 'basic', day: daysAgo(n) },
    })).json()
    const e = emotions[topicId]
    await request.post(`${BACKEND}/lessons/emotion/walks/${walk.id}/answer`, { data: { selected: [i % 3 ? e.word : e.opposite] } })
    const talk = await (await request.post(`${BACKEND}/lessons/story/walks/${walk.id}/talk`, { data: {} })).json()
    await request.post(`${BACKEND}/conversations/${talk.conversation_id}/turn`, { data: { choice_index: 0, input_mode: i % 2 ? 'voice' : 'picture' } })
    await request.post(`${BACKEND}/walks/${walk.id}/complete`)
  }
  await page.evaluate(({ key, records }) => {
    const s = JSON.parse(localStorage.getItem(key))
    s.records = records
    localStorage.setItem(key, JSON.stringify(s))
  }, { key: STORAGE_KEY, records: past.map((n, i) => ({ date: daysAgo(n), topic: emotions[topicIds[i % topicIds.length]].label })) })
  await page.reload()
  await page.getByRole('button', { name: '산책 이어가기' }).click()

  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  const shot = async (name) => { await settle(page); await page.screenshot({ path: `${folder}guardian/${name}.png` }) }
  const back = async () => {
    await page.getByRole('dialog').getByRole('button', { name: '뒤로 가기' }).click()
    await expect(settings).toBeVisible()
  }

  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  await shot('02a-보호자로그인')
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '비밀번호를 잊었어요' }).click()
  const reset = page.getByRole('dialog', { name: '비밀번호 재설정' })
  await shot('02e-비밀번호재설정')
  await reset.getByLabel('이메일 주소').fill('parent@example.com')
  await reset.getByRole('button', { name: '재설정 코드 받기' }).click()
  await expect(reset.getByRole('alert')).toBeVisible()
  await shot('02f-비밀번호재설정-메일없음')
  await reset.getByRole('button', { name: '뒤로 가기' }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '계정 만들기' }).click()
  const signup = page.getByRole('dialog', { name: '보호자 계정 만들기' })
  await shot('02b-보호자계정만들기')
  await signup.getByLabel('비밀번호 (8자 이상)').fill('forest-e2e-pass')
  await signup.getByRole('button', { name: '가입하기' }).click()
  const account = page.getByRole('dialog', { name: '보호자 계정' })
  await expect(account.getByRole('status')).toContainText('옮겼어요')
  await shot('02c-보호자계정')
  await back()
  await shot('01-설정')

  await page.getByRole('button', { name: /학습 대시보드/ }).click()
  const dashboard = page.getByRole('dialog', { name: /학습 대시보드/ })
  await expect(dashboard.locator('.dashboard-week')).toBeVisible()
  await shot('03-대시보드-주간')
  await dashboard.getByRole('button', { name: '월간' }).click()
  await expect(dashboard.locator('.dashboard-chart')).toBeVisible()
  await shot('04-대시보드-월간')
  await back()

  for (const [name, tile] of [['05-학습리포트', /학습 리포트/], ['06-스티커판', /스티커판/], ['07-숲친구', /숲 친구/], ['08-표정카드', /표정 카드/], ['09-학습진단', /학습 진단/]]) {
    await settings.getByRole('button', { name: tile }).click()
    await shot(name)
    await back()
  }
})

// Sign-in and consent screens (SHOTS_OUT=guardian-after2). The e2e server runs with email verification and
// consent off, so the routes that change when they are on answer here the way the server does then.
test('인증·동의 화면 @shots', async ({ page, browser }, info) => {
  test.skip(info.project.name !== 'landscape')
  test.setTimeout(180_000)
  const json = (route, status, body) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
  const email = `shots-consent-${Date.now()}@example.com`
  const state = { accepted: false, camera: false, microphone: false, cameraEnabled: false, microphoneEnabled: false }
  const media = (url) => ({
    child_id: url.split('/children/')[1].split('/')[0], version: 'draft-media-v1', general_accepted: state.accepted,
    camera: state.camera, microphone: state.microphone, azure_speech: false,
    camera_eligible: state.accepted && state.camera && state.cameraEnabled,
    microphone_eligible: state.accepted && state.microphone && state.microphoneEnabled, azure_speech_eligible: false,
  })
  await page.route('**/auth/forgot-password', (route) => json(route, 200, { message: 'ok' }))
  await page.route('**/auth/signup', async (route) => {
    await route.fetch()
    await json(route, 201, { email, verification_required: true, message: '인증 이메일을 확인해 주세요.' })
  })
  await page.route('**/auth/verify-email', (route) => json(route, 200, { message: 'ok' }))
  await page.route('**/auth/consent', (route) => {
    if (route.request().method() === 'POST') state.accepted = true
    return json(route, 200, { version: 'draft-v1', accepted: state.accepted, accepted_at: null, required: true })
  })
  await page.route('**/auth/consent/withdraw', (route) => {
    state.accepted = false
    return json(route, 200, { version: 'draft-v1', accepted: false, accepted_at: null, required: true })
  })
  await page.route('**/auth/consent/history**', (route) => json(route, 200, { total: 1, items: [
    { version: 'draft-v1', accepted: true, accepted_at: new Date().toISOString(), withdrawn_at: null }] }))
  await page.route('**/children', (route) => (route.request().method() === 'POST' && !state.accepted
    ? json(route, 403, { detail: { code: 'GENERAL_CONSENT_REQUIRED', message: '먼저 개인정보 처리에 동의해 주세요.' } })
    : route.fallback()))
  await page.route('**/children/*/consent/media', (route) => json(route, 200, media(route.request().url())))
  await page.route('**/children/*/consent/media/history**', (route) => json(route, 200, { child_id: 'c', total: 2, items: [
    { version: 'draft-media-v1', scope: 'camera', accepted: true, recorded_at: new Date().toISOString() },
    { version: 'draft-media-v1', scope: 'microphone', accepted: false, recorded_at: new Date(Date.now() - 60_000).toISOString() }] }))
  await page.route('**/children/*/consent/media/*', (route) => {
    if (route.request().method() !== 'PUT') return route.fallback()
    state[route.request().url().split('/').pop()] = route.request().postDataJSON().accepted
    return json(route, 200, media(route.request().url()))
  })
  await page.route('**/children/*/settings', (route) => {
    if (route.request().method() === 'PATCH') Object.assign(state, {
      ...('camera_enabled' in route.request().postDataJSON() && { cameraEnabled: route.request().postDataJSON().camera_enabled }),
      ...('microphone_enabled' in route.request().postDataJSON() && { microphoneEnabled: route.request().postDataJSON().microphone_enabled }),
    })
    return json(route, 200, { child_id: 'c', settings: { voice_provider: 'device', camera_enabled: state.cameraEnabled,
      microphone_enabled: state.microphoneEnabled, reduced_motion: false } })
  })

  const shot = async (name, p = page) => { await settle(p); await p.screenshot({ path: `${folder}guardian/${name}.png` }) }
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email })
  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  const login = page.getByRole('dialog', { name: '보호자 로그인' })

  // Password reset: the six-digit code step.
  await login.getByRole('button', { name: '비밀번호를 잊었어요' }).click()
  const reset = page.getByRole('dialog', { name: '비밀번호 재설정' })
  await reset.getByRole('button', { name: '재설정 코드 받기' }).click()
  await expect(reset.getByLabel('재설정 코드 (6자리 숫자)')).toBeVisible()
  await shot('10-비밀번호재설정-코드')
  await reset.getByRole('button', { name: '뒤로 가기' }).click()

  // Sign-up → email verification.
  await login.getByRole('button', { name: '계정 만들기' }).click()
  const signup = page.getByRole('dialog', { name: '보호자 계정 만들기' })
  await signup.getByLabel('비밀번호 (8자 이상)').fill('forest-e2e-pass')
  await signup.getByRole('button', { name: '가입하기' }).click()
  const verify = page.getByRole('dialog', { name: '이메일 인증' })
  await verify.getByLabel('인증 코드 (6자리 숫자)').fill('123456')
  await shot('11-이메일인증')
  await verify.getByRole('button', { name: '인증하기' }).click()

  // Consent.
  const consent = page.getByRole('dialog', { name: '개인정보 수집·이용 동의' })
  await expect(consent).toBeVisible()
  await shot('12a-동의-체크전')
  await consent.getByLabel('[필수] 개인정보 수집·이용 동의').check()
  await consent.getByRole('button', { name: '자세히 보기' }).click()
  await shot('12b-동의-체크-자세히')
  await consent.getByRole('button', { name: '동의하고 시작' }).click()

  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  await expect(settings.getByRole('button', { name: /개인정보·권한/ })).toContainText('카메라 꺼짐')
  await shot('13-설정-개인정보권한카드')
  await settings.getByRole('button', { name: /학습 대시보드/ }).click()
  const dashboard = page.getByRole('dialog', { name: '학습 대시보드' })
  await expect(dashboard.locator('.dashboard-media')).toBeVisible()
  await shot('14-대시보드-동의꺼짐')
  await dashboard.getByRole('button', { name: '뒤로 가기' }).click()

  await settings.getByRole('button', { name: /개인정보·권한/ }).click()
  const privacy = page.getByRole('dialog', { name: '개인정보·권한' })
  await privacy.getByRole('switch', { name: '카메라' }).click()
  await expect(privacy.getByRole('switch', { name: '카메라' })).toHaveAttribute('aria-checked', 'true')
  await shot('15-개인정보권한')
  // Camera on, microphone off: the dashboard names only the microphone.
  await privacy.getByRole('button', { name: '뒤로 가기' }).click()
  await settings.getByRole('button', { name: /학습 대시보드/ }).click()
  await expect(dashboard.locator('.dashboard-media')).toHaveText(/^마이크 동의가/)
  await shot('14b-대시보드-마이크만꺼짐')
  await dashboard.getByRole('button', { name: '뒤로 가기' }).click()
  await settings.getByRole('button', { name: /개인정보·권한/ }).click()
  await privacy.getByRole('button', { name: '동의 기록 보기' }).click()
  await expect(page.getByRole('dialog', { name: '동의 기록' }).getByRole('listitem').first()).toBeVisible()
  await shot('16-동의기록')
  await page.getByRole('dialog', { name: '동의 기록' }).getByRole('button', { name: '뒤로 가기' }).click()
  await privacy.getByRole('button', { name: '개인정보 동의 철회' }).click()
  await expect(page.getByRole('dialog', { name: '개인정보 동의 철회' })).toBeVisible()
  await shot('17-동의철회-확인')

  // A device that is not signed in, whose records the server refuses.
  const context = await browser.newContext({ ...info.project.use })
  const other = await context.newPage()
  await other.route('**/walks', (route) => (route.request().method() === 'POST'
    ? json(route, 401, { detail: { code: 'LOGIN_REQUIRED', message: '보호자 로그인이 필요해요.' } }) : route.fallback()))
  await seedSession(other, { topicId: 'joy', activity: { phase: 'book', bookPage: 0 } })
  await prepare(other)
  await other.goto(ONLINE)
  await other.getByRole('button', { name: '산책 이어가기' }).click()
  await expect(other.locator('.tale-diorama')).toBeVisible()
  await expect.poll(async () => (await other.evaluate(() => localStorage.getItem('maeum-forest.guardian.v1'))) || '').toContain('"loginNeeded":true')
  await other.getByRole('button', { name: '보호자', exact: true }).click()
  const gate = other.getByRole('dialog', { name: '보호자 비밀번호' })
  await gate.getByLabel('비밀번호 입력 (숫자 4자리)').fill('2580')
  await gate.getByLabel('비밀번호 확인').fill('2580')
  await gate.getByRole('button', { name: '저장', exact: true }).click()
  await expect(other.locator('.forest-login-note')).toBeVisible()
  await shot('18-로그인안내', other)
  await other.setViewportSize({ width: 820, height: 1180 })
  await shot('18b-로그인안내-세로', other)
  await context.close()
})
