// A device that is not signed in, on a server that requires consent: the server refuses its records (401
// LOGIN_REQUIRED). The e2e server runs with the setting off, so the walk route answers that way here.
import { expect, test } from '@playwright/test'
import { ONLINE } from './ports.js'
import { GUARDIAN_KEY, PIN, prepare, readStored, seedSession } from './helpers.js'

const refuse = (route) => route.fulfill({ status: 401, contentType: 'application/json',
  body: JSON.stringify({ detail: { code: 'LOGIN_REQUIRED', message: '보호자 로그인이 필요해요.' } }) })

// The guardian menu on a seeded device: the PIN is made on the first open.
async function openMenu(page) {
  await page.getByRole('button', { name: '보호자', exact: true }).click()
  const gate = page.getByRole('dialog', { name: '보호자 비밀번호' })
  await gate.getByLabel('비밀번호 입력 (숫자 4자리)').fill(PIN)
  await gate.getByLabel('비밀번호 확인').fill(PIN)
  await gate.getByRole('button', { name: '저장', exact: true }).click()
  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  await expect(settings).toBeVisible()
  return settings
}

for (const refused of [true, false]) {
  test(`로그인 안 한 기기${refused ? '의 기록을 서버가 거절하면' : '라도 서버가 받으면'}: 아이 화면은 그대로, 보호자 설정 맨 위 로그인 안내는 ${refused ? '보인다' : '없다'}`, async ({ page }) => {
    if (refused) await page.route('**/walks', (route) => (route.request().method() === 'POST' ? refuse(route) : route.fallback()))
    // A lesson in progress without a walk id: opening it starts a walk on the server.
    await seedSession(page, { topicId: 'joy', activity: { phase: 'book', bookPage: 0 } })
    await prepare(page)
    await page.goto(ONLINE)
    await page.getByRole('button', { name: '산책 이어가기' }).click()
    await expect(page.locator('.tale-diorama')).toBeVisible()
    if (refused) await expect.poll(async () => (await readStored(page, GUARDIAN_KEY))?.loginNeeded).toBe(true)
    else await expect.poll(async () => (await readStored(page, 'maeum-forest.walk.v1'))?.walkId).toBeTruthy()
    await expect(page.locator('main')).not.toContainText('로그인') // nothing on the child's screen

    const settings = await openMenu(page)
    const note = settings.locator('.forest-login-note')
    if (!refused) return expect(note).toHaveCount(0)
    await expect(note).toHaveText(/로그인하면 학습 기록이 저장돼요/)
    // One line above the first group: the words on the left, a small 로그인 button on the right.
    const button = note.getByRole('button', { name: '로그인' })
    const [noteBox, first, words, buttonBox] = await Promise.all([note.boundingBox(), settings.locator('.forest-panel-group').first().boundingBox(),
      note.locator('p').boundingBox(), button.boundingBox()])
    expect(noteBox.y).toBeLessThan(first.y)
    expect(noteBox.height).toBeLessThan(70)
    expect(words.x + words.width).toBeLessThanOrEqual(buttonBox.x)
    expect(buttonBox.width).toBeLessThan(noteBox.width / 3)
    // The panel stays on the screen; whatever does not fit scrolls inside it, down to the last tile.
    const viewport = page.viewportSize()
    const panel = await settings.boundingBox()
    expect(panel.y).toBeGreaterThanOrEqual(0)
    expect(panel.y + panel.height).toBeLessThanOrEqual(viewport.height)
    const last = settings.locator('.forest-panel-tile').last()
    await last.scrollIntoViewIfNeeded()
    const lastBox = await last.boundingBox()
    expect(lastBox.y + lastBox.height).toBeLessThanOrEqual(panel.y + panel.height)
    await button.click()
    await expect(page.getByRole('dialog', { name: '보호자 로그인' })).toBeVisible()
  })
}
