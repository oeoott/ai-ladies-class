import { expect, test } from '@playwright/test'
import { BACKEND, OFFLINE, ONLINE } from './ports.js'
import { completePrecheck, GUARDIAN_KEY, onboard, prepare, readStored, submitGuardianPin } from './helpers.js'

const screen = (page, name) => page.getByRole('main', { name, exact: true })
const button = (view, name) => view.getByRole('button', { name, exact: true })
const password = 'forest-e2e-pass'

async function firstVisit(page, action) {
  await button(page, '시작하기').click()
  await expect(screen(page, '두들에 온 걸 환영해!')).toBeVisible()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await button(page.getByRole('group', { name: '계정 선택' }), action).click()
}

test('서버 없이 처음이에요를 누르면 보호자 이메일과 비밀번호를 거쳐 사전 체크를 진행한다', async ({ page }) => {
  await prepare(page)
  await page.goto(OFFLINE)
  await onboard(page)
  await expect(page.locator('.journey-progress')).toBeVisible()
})

test('처음이에요: 이름과 계정 정보를 입력하고 보호자 비밀번호를 설정한다', async ({ page, request }, info) => {
  const email = `first-signup-${info.project.name}-${Date.now()}@example.com`
  await prepare(page)
  await page.goto(ONLINE)
  const entranceFontSize = await button(page, '시작하기').evaluate((element) => getComputedStyle(element).fontSize)
  await firstVisit(page, '처음이에요')
  const signup = screen(page, '계정 만들기')
  await expect(signup.getByText('이 기기의 학습 기록을 계정에 보관해요.')).toHaveCount(0)
  const signupButton = button(signup, '가입하기')
  await expect(signupButton).toHaveCSS('height', '66px')
  await expect(signupButton).toHaveCSS('font-size', '24px')
  await signup.getByLabel('아이 이름').fill('김아름')
  await signup.getByLabel('이메일 주소').fill(email)
  await signup.getByLabel('비밀번호 (8자 이상)').fill(password)
  await signup.getByLabel('자동 로그인').check()
  await signupButton.click()
  const pin = screen(page, '보호자 비밀번호')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(pin.getByText('보호자 설정으로 접속할 때 사용돼요.')).toHaveCSS('font-weight', '700')
  const pinButton = button(pin, '비밀번호 저장')
  await expect(pinButton).toHaveCSS('font-size', '24px')
  await expect(pinButton).toHaveCSS('height', '66px')
  await submitGuardianPin(page)
  await expect(page.locator('main.learning-precheck h1')).toContainText('아름이에 대해 알려주세요!')
  await expect(page.locator('main.learning-precheck h1')).not.toContainText('김아름')
  const precheckButton = button(page.locator('.precheck-intro'), '시작하기')
  await expect(precheckButton).toHaveCSS('font-size', entranceFontSize)
  await expect(precheckButton).toHaveCSS('background-color', 'rgb(40, 110, 73)')
  await completePrecheck(page)
  const guardian = await readStored(page, GUARDIAN_KEY)
  expect(guardian.token).toBeTruthy()
  await expect.poll(async () => {
    const children = await request.get(BACKEND + '/children', { headers: { Authorization: 'Bearer ' + guardian.token } })
    return (await children.json())[0]?.nickname
  }).toBe('김아름')
})

test('이미 가입했어요: 로그인하면 사전 체크로 이동하고 자동 로그인 선택을 적용한다', async ({ page, request }, info) => {
  const email = `first-login-${info.project.name}-${Date.now()}@example.com`
  expect((await request.post(BACKEND + '/auth/signup', { data: { email, password } })).ok()).toBe(true)
  await prepare(page)
  await page.goto(ONLINE)
  await firstVisit(page, '이미 가입했어요')
  const login = screen(page, '보호자 로그인')
  await login.getByLabel('이메일 주소').fill(email)
  await login.getByLabel('비밀번호', { exact: true }).fill(password)
  await expect(login.getByLabel('자동 로그인')).not.toBeChecked()
  await button(login, '로그인').click()
  await expect(page.locator('main.learning-precheck')).toBeVisible()
  await expect(screen(page, '보호자 비밀번호')).toHaveCount(0)
  const guardian = await readStored(page, GUARDIAN_KEY)
  expect(guardian.token).toBeNull()
  expect(guardian.email).toBe(email)
  expect(await page.evaluate(() => sessionStorage.getItem('maeum-forest.report-recipient.v1'))).toBe(email)
  expect(await page.evaluate(() => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }))).not.toContain(password)
})
