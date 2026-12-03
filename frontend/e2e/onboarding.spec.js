// First visit: ← one step back on every screen after the first question.
import { expect, test } from '@playwright/test'
import { OFFLINE } from './ports.js'
import { PIN, prepare } from './helpers.js'

const dialog = (page, name) => page.getByRole('dialog', { name })
const back = (page) => page.getByRole('dialog').getByRole('button', { name: '뒤로 가기' })

async function savePin(page) {
  const gate = dialog(page, '보호자 비밀번호')
  await gate.getByLabel('새 비밀번호 (숫자 4자리)').fill(PIN)
  await gate.getByLabel('비밀번호 한 번 더').fill(PIN)
  await gate.getByRole('button', { name: '비밀번호 저장' }).click()
}

test('첫 방문: 둘째 화면부터 ← 로 한 단계씩 돌아가고, 첫 질문에는 X만 있다 (서버 없음)', async ({ page }) => {
  await prepare(page)
  await page.goto(OFFLINE)
  await page.getByRole('button', { name: '시작하기', exact: true }).click()

  const together = dialog(page, '부모님과 함께 있나요?')
  await expect(together.getByRole('button', { name: '닫기' })).toBeVisible()
  await expect(back(page)).toHaveCount(0)

  // 혼자 있어요 → 부모님 부르기 ← 함께 있나요?
  await together.getByRole('button', { name: '혼자 있어요' }).click()
  await back(page).click()
  await together.getByRole('button', { name: '혼자 있어요' }).click()
  // 부모님 이메일 ← goes back to where it was opened from.
  await dialog(page, '부모님을 불러 주세요').getByRole('button', { name: '부모님이 오셨어요' }).click()
  await expect(dialog(page, '부모님 이메일')).toBeVisible()
  await back(page).click()
  await expect(dialog(page, '부모님을 불러 주세요')).toBeVisible()
  await back(page).click()
  await together.getByRole('button', { name: '함께 있어요' }).click()
  const signup = dialog(page, '부모님 이메일')
  await back(page).click()
  await together.getByRole('button', { name: '함께 있어요' }).click()

  // 비밀번호 ← 이메일 (the typed address stays).
  await signup.getByRole('textbox', { name: '보호자 이메일' }).fill('parent@example.com')
  await signup.getByRole('button', { name: '다음' }).click()
  await expect(dialog(page, '보호자 비밀번호')).toBeVisible()
  await back(page).click()
  await expect(signup.getByRole('textbox', { name: '보호자 이메일' })).toHaveValue('parent@example.com')
  await signup.getByRole('button', { name: '다음' }).click()
  await savePin(page)

  // 표정 카드 ← 비밀번호: the password is saved now, so it is asked, not made again.
  await expect(dialog(page, '어떤 얼굴로 연습할까요?')).toBeVisible()
  await back(page).click()
  const gate = dialog(page, '보호자 비밀번호')
  await gate.getByLabel('비밀번호 (숫자 4자리)').fill(PIN)
  await gate.getByRole('button', { name: '열기' }).click()

  // 친구 고르기 ← 표정 카드, 친구 인사 ← 친구 고르기.
  await dialog(page, '어떤 얼굴로 연습할까요?').getByRole('button', { name: '남자아이' }).click()
  await expect(dialog(page, '어떤 친구와 함께할까요?')).toBeVisible()
  await back(page).click()
  await dialog(page, '어떤 얼굴로 연습할까요?').getByRole('button', { name: '남자아이' }).click()
  await dialog(page, '어떤 친구와 함께할까요?').getByRole('button', { name: '토끼 보리' }).click()
  await expect(page.getByRole('dialog')).toContainText('함께 시작하기')
  await back(page).click()
  await dialog(page, '어떤 친구와 함께할까요?').getByRole('button', { name: '사자 라온' }).click()
  await page.getByRole('dialog').getByRole('button', { name: '함께 시작하기' }).click()
  await expect(page.getByRole('heading', { name: '기쁜 얼굴을 눌러 보아요.', exact: true })).toBeVisible({ timeout: 20_000 })
})
