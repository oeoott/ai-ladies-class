// The consent preview never changes the saved speech setting. The speech checks block actual Azure traffic.
import { expect, test } from '@playwright/test'
import { BACKEND, ONLINE } from './ports.js'
import { PIN, newDeviceId, prepare, seedSession, startWalk, tales, talkTitle, topicIds, voiceNote } from './helpers.js'
import { SPEECH_KEY } from '../src/speechSettings.js'

const topicId = topicIds[0]
const tale = tales[topicId]

async function blockMicrosoft(page) {
  const outside = []
  await page.route(/microsoft\.com/, (route) => { outside.push(route.request().url()); return route.abort() })
  await page.routeWebSocket(/microsoft\.com/, (ws) => { outside.push(ws.url()); ws.close() })
  return outside
}

async function openAt(page, request) {
  const deviceId = newDeviceId()
  const walkId = await startWalk(request, { deviceId, topicId })
  await seedSession(page, { topicId, walkId, deviceId, activity: { phase: 'consequence', branch: 0 } })
  await prepare(page)
  await page.goto(ONLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await expect(page.getByRole('heading', { name: tale.actions[0].title })).toBeVisible()
  return deviceId
}

async function closeDialogs(page) {
  while (await page.getByRole('dialog').count()) await page.getByRole('dialog').getByRole('button', { name: '닫기' }).first().click()
}

async function guardianSpeech(page) {
  // a seeded session has no guardian PIN yet: the gate asks to set one first
  await page.getByRole('button', { name: '보호자', exact: true }).click()
  const gate = page.getByRole('dialog', { name: '보호자 비밀번호' })
  await gate.getByLabel('새 비밀번호 (숫자 4자리)').fill(PIN)
  await gate.getByLabel('비밀번호 한 번 더').fill(PIN)
  await gate.getByRole('button', { name: '비밀번호 저장' }).click()
  await expect(page.getByRole('dialog', { name: '보호자 설정' })).toBeVisible()
  return page.getByRole('button', { name: /카메라 및 음성/ })
}

const azureSetting = { provider: 'azure', consentAt: '2026-11-28T00:00:00Z' }
const seedAzure = (page) => page.addInitScript(({ key, value }) =>
  localStorage.setItem(key, JSON.stringify(value)), { key: SPEECH_KEY, value: azureSetting })

test('카메라와 음성 동의 시연은 기존 설정을 변경하지 않고, Azure 서버 설정이 없으면 기기에서 인식한다', async ({ page, request }) => {
  const outside = await blockMicrosoft(page)
  await seedAzure(page)
  await openAt(page, request)
  const tile = await guardianSpeech(page)
  await tile.click()
  const panel = page.getByRole('dialog', { name: '카메라 및 음성 설정' })
  const camera = panel.getByRole('switch', { name: '카메라 사용 동의' })
  const azure = panel.getByRole('switch', { name: '음성 인식 Azure 전송 동의' })
  await expect(camera).not.toBeChecked()
  await expect(azure).toBeChecked()
  await camera.click()
  await expect(azure).toBeChecked()
  await azure.click()
  await expect(camera).toBeChecked()
  await panel.getByRole('button', { name: '뒤로 가기' }).click()
  const confirm = page.getByRole('dialog', { name: '변경한 설정을 저장할까요?' })
  await confirm.getByRole('button', { name: '설정 저장' }).click()
  await expect(page.getByRole('status').filter({ hasText: '시연 설정이 저장되었어요.' })).toBeVisible()
  expect(await page.evaluate((key) => JSON.parse(localStorage.getItem(key)), SPEECH_KEY)).toEqual(azureSetting)
  await closeDialogs(page)
  await page.getByRole('button', { name: '친구와 대화하기' }).click()
  await expect(page.getByRole('heading', { name: talkTitle() })).toBeVisible()
  // the on-device path as before (prepare() gives this browser the tests' fake on-device recognizer):
  // the earlier Azure choice is not used because the server has no Azure Speech
  const tokens = []
  page.on('request', (r) => { if (r.url().endsWith('/speech/token')) tokens.push(r.url()) })
  await page.getByRole('button', { name: '말로 답하기' }).click()
  await expect(voiceNote(page)).not.toBeEmpty()
  expect(tokens).toEqual([])
  expect(outside).toEqual([])
})

test('기존 동의로 Azure를 쓰다가 연결이 실패하면 문구 선택으로 이어 간다', async ({ page, request }) => {
  const outside = await blockMicrosoft(page)
  await seedAzure(page)
  const tokenBodies = []
  await page.route(BACKEND + '/speech/status', (route) => route.fulfill({ json: { available: true, language: 'ko-KR' } }))
  await page.route(BACKEND + '/speech/token', (route) => {
    tokenBodies.push(route.request().postDataJSON())
    return route.fulfill({ json: { token: 'fake-token', region: 'koreacentral', language: 'ko-KR', voice: 'ko-KR-SunHiNeural', expires_in: 540 } })
  })
  const turns = []
  page.on('request', (r) => { if (/\/conversations\/[^/]+\/turn$/.test(r.url())) turns.push(r.postDataJSON()) })
  const deviceId = await openAt(page, request)

  await page.getByRole('button', { name: '친구와 대화하기' }).click()
  await expect(page.getByRole('heading', { name: talkTitle() })).toBeVisible()
  await page.getByRole('button', { name: '말로 답하기' }).click()
  await expect(voiceNote(page)).toHaveText('화면에서 하고 싶은 말을 눌러 보아요.', { timeout: 20_000 })
  await expect(page.getByRole('button', { name: tale.talk.choices[0], exact: true })).toBeEnabled()
  expect(turns).toEqual([]) // nothing heard, nothing sent
  expect(tokenBodies.length).toBeGreaterThan(0)
  expect(tokenBodies.every((b) => Object.keys(b).join() === 'child_id' && b.child_id === deviceId)).toBe(true)
  expect(outside.length).toBeGreaterThan(0) // the SDK tried Azure and was blocked here
  expect(outside.every((u) => /microsoft\.com/.test(u))).toBe(true)
})
