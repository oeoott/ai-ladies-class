import { expect, test } from '@playwright/test'
import { ONLINE } from './ports.js'
import { prepare, seedSession, topicIds } from './helpers.js'

test('숲 입구와 산책 완료 화면에서 놀이 선택을 제공하지 않는다', async ({ page }) => {
  await seedSession(page, {
    topicId: topicIds[0],
    activity: { phase: 'ending', branch: 0, choice: 0, extraChoice: 0 },
  })
  await prepare(page)
  await page.goto(ONLINE)
  await expect(page.getByRole('button', { name: /놀이 골라서/ })).toHaveCount(0)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await page.getByRole('button', { name: '동화 놀이 마치기' }).click()
  await expect(page.getByRole('heading', { name: '동화 놀이를 마쳤어요' })).toBeVisible()
  await page.getByRole("button", { name: "산책 마치기" }).click()
  await expect(page.getByRole("button", { name: "스티커판 보기" })).toBeVisible()
  await expect(page.getByText('한 번 더 만나고 싶은 마음')).toHaveCount(0)
  await expect(page.getByText('한 번 더 하고 싶은 놀이')).toHaveCount(0)
  await expect(page.getByRole('button', { name: '산책 마치기' })).toBeVisible()
})
