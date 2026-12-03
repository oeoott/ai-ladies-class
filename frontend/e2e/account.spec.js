// Guardian account deletion from the guardian panel (server on).
import { expect, test } from '@playwright/test'
import { BACKEND, ONLINE } from './ports.js'
import { DEVICE_KEY, GUARDIAN_KEY, onboard, openGuardian, prepare, readStored } from './helpers.js'

test('계정과 기록 삭제: 비밀번호를 한 번 더 확인하고, 지우면 로그인 안 함 상태와 새 기기 id가 된다', async ({ page, request }, info) => {
  await prepare(page)
  await page.goto(ONLINE)
  const email = `delete-${info.project.name}-${Date.now()}@example.com`
  await onboard(page, { email })

  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '계정 만들기' }).click()
  const signup = page.getByRole('dialog', { name: '보호자 계정 만들기' })
  await signup.getByLabel('비밀번호 (8자 이상)').fill('forest-e2e-pass')
  await signup.getByRole('button', { name: '가입하기' }).click()
  const account = page.getByRole('dialog', { name: '보호자 계정' })
  await expect(account).toContainText('숲 친구 이름 라온')
  const before = await readStored(page, GUARDIAN_KEY)
  const deviceBefore = await page.evaluate((key) => localStorage.getItem(key), DEVICE_KEY)

  // 로그아웃 stays the secondary button; the delete link sits under a thin line, 24px or more below, 48px tall.
  const logout = account.getByRole('button', { name: '로그아웃' })
  const remove = account.getByRole('button', { name: '계정과 기록 삭제' })
  await expect(logout).toHaveClass('forest-panel-secondary')
  await expect(remove).toHaveClass('forest-panel-link')
  const [out, del, line] = await Promise.all([logout.boundingBox(), remove.boundingBox(),
    account.locator('.forest-account-delete').boundingBox()])
  expect(line.y - (out.y + out.height)).toBeGreaterThanOrEqual(24)
  expect(del.y).toBeGreaterThan(line.y)
  expect(del.height).toBeGreaterThanOrEqual(48)

  await remove.click()
  const confirm = page.getByRole('dialog', { name: '계정과 기록 삭제' })
  await expect(confirm).toContainText('지운 기록은 되돌릴 수 없어요.')
  await confirm.getByLabel('비밀번호').fill('not-the-password')
  await confirm.getByRole('button', { name: '삭제하기' }).click()
  await expect(confirm.getByRole('alert')).toHaveText('비밀번호를 확인해 주세요.')
  expect((await request.get(BACKEND + '/me', { headers: { Authorization: 'Bearer ' + before.token } })).status()).toBe(200)

  await confirm.getByLabel('비밀번호').fill('forest-e2e-pass')
  await confirm.getByRole('button', { name: '삭제하기' }).click()
  await expect(confirm.getByRole('status')).toHaveText('계정과 학습 기록을 지웠어요.')
  expect((await request.get(BACKEND + '/me', { headers: { Authorization: 'Bearer ' + before.token } })).status()).toBe(401)
  expect((await readStored(page, GUARDIAN_KEY)).token).toBeNull()
  const deviceAfter = await page.evaluate((key) => localStorage.getItem(key), DEVICE_KEY)
  expect(deviceAfter).toMatch(/^device-/)
  expect(deviceAfter).not.toBe(deviceBefore)

  await confirm.getByRole('button', { name: '설정으로 돌아가기' }).click()
  await expect(page.getByRole('button', { name: /보호자 계정/ })).toContainText('로그인 안 함')
})

test('보호자 메뉴: ←는 설정으로, X는 메뉴를 닫고, 비밀번호 재설정은 메일이 없으면 안내한다', async ({ page }) => {
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email: `menu-${Date.now()}@example.com` })
  await openGuardian(page)
  const settings = page.getByRole('dialog', { name: '보호자 설정' })

  // Every tile has one small line, '아직 없어요' when there is nothing yet.
  for (const [tile, detail] of [
    [/학습 대시보드/, '아직 없어요'], [/학습 리포트/, '아직 없어요'], [/스티커판/, '아직 없어요'],
    /* 학습 진단 전 */ [/학습 진단/, '아직 없어요'], [/숲 친구/, '사자'], [/표정 카드/, '남자아이'], [/보호자 계정/, '로그인 안 함'],
  ]) await expect(settings.getByRole('button', { name: tile }).locator('.forest-panel-row-detail')).toHaveText(detail)
  // One tile size for the two-column tiles; 보호자 계정 alone in its group is one low row across the panel,
  // the icon left of the name and its line.
  const sizes = await settings.locator('.forest-panel-tile:not(.is-wide)').evaluateAll((tiles) => tiles.map((t) => `${t.offsetWidth}x${t.offsetHeight}`))
  expect(new Set(sizes).size).toBe(1)
  const account = settings.getByRole('button', { name: /보호자 계정/ })
  await expect(account).toHaveClass(/is-wide/)
  const [one, wide, icon, name] = await Promise.all([settings.getByRole('button', { name: /학습 대시보드/ }).boundingBox(), account.boundingBox(),
    account.locator('.forest-panel-row-icon').boundingBox(), account.locator('.forest-panel-tile-title').boundingBox()])
  expect(wide.width).toBeGreaterThan(one.width * 2)
  expect(wide.height).toBeLessThan(one.height)
  expect(icon.x + icon.width).toBeLessThanOrEqual(name.x)

  // ← back to the settings from each sub-screen; no '설정으로 돌아가기' left on 스티커판 and 학습 진단.
  for (const [tile, name] of [[/학습 리포트/, '학습 리포트'], [/스티커판/, '스티커판'], [/학습 진단/, '학습 진단을 다시 할까요?'],
    [/숲 친구/, '나의 숲 친구 만들기'], [/표정 카드/, '어떤 얼굴로 연습할까요?'], [/보호자 계정/, '보호자 로그인']]) {
    await settings.getByRole('button', { name: tile }).click()
    const screen = page.getByRole('dialog', { name })
    await expect(screen.getByRole('button', { name: '설정으로 돌아가기' })).toHaveCount(0)
    await screen.getByRole('button', { name: '뒤로 가기' }).click()
    await expect(settings).toBeVisible()
  }

  // The face in use and the forest friend name field.
  await settings.getByRole('button', { name: /표정 카드/ }).click()
  const faces = page.getByRole('dialog', { name: '어떤 얼굴로 연습할까요?' })
  await expect(faces.getByRole('button', { name: '남자아이' })).toHaveAttribute('aria-pressed', 'true')
  await expect(faces.getByRole('button', { name: '여자아이' })).toHaveAttribute('aria-pressed', 'false')
  await faces.getByRole('button', { name: '뒤로 가기' }).click()
  await settings.getByRole('button', { name: /숲 친구/ }).click()
  const studio = page.getByRole('dialog', { name: '나의 숲 친구 만들기' })
  const nameField = studio.getByLabel(/이름/)
  await expect(nameField).toHaveValue('')
  await expect(nameField).toHaveAttribute('placeholder', '이름을 지어 주세요')
  await expect(studio.locator('figcaption')).toHaveCount(0)
  await nameField.fill('콩이')
  await expect(studio.locator('figcaption')).toHaveText('콩이')
  // Four equal cells a row in every group (empty cells left empty): 가방 장식's four stay on one row.
  const widths = await studio.locator('.studio-choice').evaluateAll((all) => all.map((c) => Math.round(c.getBoundingClientRect().width)))
  expect(Math.max(...widths) - Math.min(...widths)).toBeLessThanOrEqual(1)
  const charmTops = await studio.getByRole('group', { name: '가방 장식' }).locator('.studio-choice')
    .evaluateAll((all) => all.map((c) => Math.round(c.getBoundingClientRect().top)))
  expect(charmTops).toHaveLength(4)
  expect(new Set(charmTops).size).toBe(1)
  // Every label on one line, the name in full (only the letters get smaller).
  const labels = await studio.locator('.studio-choice-label').evaluateAll((all) => all.map((l) => ({
    text: l.textContent, fits: l.getBoundingClientRect().width <= l.parentElement.clientWidth, lines: l.getClientRects().length })))
  expect(labels.map((l) => l.text)).toContain('하늘색 탐험 모자')
  for (const label of labels) expect(label, label.text).toMatchObject({ fits: true, lines: 1 })
  // The preview beside the choices, as tall as they are and close to square.
  const [preview, choices] = await Promise.all([studio.locator('.studio-portrait').boundingBox(), studio.locator('.studio-controls').boundingBox()])
  if (preview.x + preview.width <= choices.x) { // side by side (the narrow layout stacks them)
    expect(Math.abs(preview.height - choices.height)).toBeLessThanOrEqual(2)
    expect(preview.height / preview.width).toBeLessThan(1.25)
  }

  // X closes the whole menu.
  await studio.getByRole('button', { name: '닫기' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)

  // 비밀번호를 잊었어요 → reset screen; the e2e server has no mail set up (503).
  await openGuardian(page)
  await settings.getByRole('button', { name: /보호자 계정/ }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '비밀번호를 잊었어요' }).click()
  const reset = page.getByRole('dialog', { name: '비밀번호 재설정' })
  await reset.getByLabel('이메일 주소').fill('parent@example.com')
  await reset.getByRole('button', { name: '재설정 코드 받기' }).click()
  await expect(reset.getByRole('alert')).toHaveText('지금은 메일을 보낼 수 없어요. 잠시 후 다시 시도해 주세요.')
  await reset.getByRole('button', { name: '뒤로 가기' }).click()
  await expect(page.getByRole('dialog', { name: '보호자 로그인' })).toBeVisible()
})

test('비밀번호 재설정: 6자리 코드와 새 비밀번호를 받고, 429·틀린 코드·다시 받을 코드를 안내한다', async ({ page }) => {
  await prepare(page)
  let forgot = 0
  await page.route('**/auth/forgot-password', (route) => {
    forgot += 1
    return forgot === 1
      ? route.fulfill({ status: 429, contentType: 'application/json', body: '{"detail":"too many"}' })
      : route.fulfill({ status: 200, contentType: 'application/json', body: '{"message":"ok"}' })
  })
  const json = (route, status, body) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
  await page.route('**/auth/reset-password', (route) => {
    const { token } = route.request().postDataJSON()
    if (token === '123456') return json(route, 200, { message: 'ok' })
    if (token === '000000') return json(route, 400, { detail: { code: 'CODE_EXPIRED', message: '코드를 다시 받아 주세요.' } })
    return json(route, 400, { detail: { code: 'INVALID_CODE', message: '재설정 코드가 맞지 않아요.' } })
  })
  await page.goto(ONLINE)
  await onboard(page, { email: `reset-${Date.now()}@example.com` })
  await openGuardian(page)
  await page.getByRole('button', { name: /보호자 계정/ }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '비밀번호를 잊었어요' }).click()
  const reset = page.getByRole('dialog', { name: '비밀번호 재설정' })
  await reset.getByRole('button', { name: '재설정 코드 받기' }).click()
  await expect(reset.getByRole('alert')).toHaveText('요청이 너무 많아요. 잠시 후 다시 시도해 주세요.')
  await reset.getByRole('button', { name: '재설정 코드 받기' }).click()
  await expect(reset.getByRole('status')).toContainText('6자리 재설정 코드를 보냈어요')
  const code = reset.getByLabel('재설정 코드 (6자리 숫자)')
  await expect(code).toHaveAttribute('inputmode', 'numeric')
  await expect(code).toHaveAttribute('autocomplete', 'one-time-code')
  await reset.getByLabel('새 비밀번호 (8자 이상)').fill('new-forest-pass')
  await code.fill('12345')
  await reset.getByRole('button', { name: '비밀번호 바꾸기' }).click()
  await expect(reset.getByRole('alert')).toHaveText('메일로 받은 6자리 숫자를 입력해 주세요.')
  await code.fill('654321')
  await reset.getByRole('button', { name: '비밀번호 바꾸기' }).click()
  await expect(reset.getByRole('alert')).toHaveText('코드가 맞지 않아요. 메일의 6자리 숫자를 확인해 주세요.')
  // 15 minutes passed or 5 wrong tries: ask for a new code, with a button for it.
  await code.fill('000000')
  await reset.getByRole('button', { name: '비밀번호 바꾸기' }).click()
  await expect(reset.getByRole('alert')).toHaveText('코드를 다시 받아 주세요.')
  await expect(reset.getByRole('button', { name: '코드 다시 받기' })).toHaveClass(/forest-panel-secondary/)
  await reset.getByRole('button', { name: '코드 다시 받기' }).click()
  await expect(code).toHaveValue('')
  await expect(reset.getByRole('alert')).toHaveCount(0)
  await code.fill(' 123 456 ') // pasted with spaces
  await expect(code).toHaveValue('123456')
  await reset.getByRole('button', { name: '비밀번호 바꾸기' }).click()
  await expect(reset.getByRole('status')).toHaveText('비밀번호를 바꿨어요. 새 비밀번호로 로그인해 주세요.')
  await reset.getByRole('button', { name: '로그인하기' }).click()
  await expect(page.getByRole('dialog', { name: '보호자 로그인' })).toBeVisible()
})

test('보호자 설정 첫 화면 맨 아래 로그아웃: 로그인했을 때만, 보조 버튼으로 따로, 한 번 묻고 로그아웃', async ({ page }, info) => {
  await prepare(page)
  await page.goto(ONLINE)
  await onboard(page, { email: `signout-${info.project.name}-${Date.now()}@example.com` })
  await openGuardian(page)
  const settings = page.getByRole('dialog', { name: '보호자 설정' })
  await expect(settings.getByRole('button', { name: /보호자 계정/ })).toContainText('로그인 안 함')
  await expect(settings.getByRole('button', { name: '로그아웃' })).toHaveCount(0) // not signed in: none

  await settings.getByRole('button', { name: /보호자 계정/ }).click()
  await page.getByRole('dialog', { name: '보호자 로그인' }).getByRole('button', { name: '계정 만들기' }).click()
  const signup = page.getByRole('dialog', { name: '보호자 계정 만들기' })
  await signup.getByLabel('비밀번호 (8자 이상)').fill('forest-e2e-pass')
  await signup.getByRole('button', { name: '가입하기' }).click()
  const account = page.getByRole('dialog', { name: '보호자 계정' })
  await expect(account).toContainText('숲 친구 이름 라온')
  await account.getByRole('button', { name: '뒤로 가기' }).click()

  // Below every tile, under a thin line, in the secondary style.
  const logout = settings.getByRole('button', { name: '로그아웃' })
  await expect(logout).toHaveClass('forest-panel-secondary')
  const [out, line, tiles] = await Promise.all([logout.boundingBox(), settings.locator('.forest-signout').boundingBox(),
    settings.locator('.forest-panel-group').last().boundingBox()])
  expect(line.y - (tiles.y + tiles.height)).toBeGreaterThanOrEqual(24)
  expect(out.y).toBeGreaterThan(line.y)
  expect(await settings.locator('.forest-signout').evaluate((el) => getComputedStyle(el).borderTopStyle)).toBe('solid')

  // One question first; 취소 keeps the account.
  await logout.click()
  await expect(settings.getByRole('status')).toHaveText('로그아웃할까요?')
  await settings.getByRole('button', { name: '취소' }).click()
  await expect(settings.getByRole('button', { name: /보호자 계정/ })).not.toContainText('로그인 안 함')
  expect((await readStored(page, GUARDIAN_KEY)).token).toBeTruthy()

  await settings.getByRole('button', { name: '로그아웃' }).click()
  await settings.getByRole('button', { name: '로그아웃' }).click()
  await expect(settings.getByRole('button', { name: /보호자 계정/ })).toContainText('로그인 안 함')
  await expect(settings.getByRole('button', { name: '로그아웃' })).toHaveCount(0)
  expect((await readStored(page, GUARDIAN_KEY)).token).toBeNull()
})
