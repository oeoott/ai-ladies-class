// 표정 거울 '표정 크게 보기' (server off): a card at 80% of the screen's short side, centred over a dark
// backdrop; it closes with the big 닫기 button, a tap on the backdrop or Escape; the page behind stays put.
import { expect, test } from '@playwright/test'
import { OFFLINE } from './ports.js'
import { prepare, seedSession } from './helpers.js'

async function open(page) {
  await seedSession(page, { topicId: 'joy', activity: {}, step: 1 })
  await prepare(page, { voice: false })
  await page.goto(OFFLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await page.getByRole('button', { name: '표정 크게 보기' }).click()
  const zoom = page.getByRole('dialog', { name: '표정 크게 보기' })
  await expect(zoom).toBeVisible()
  return zoom
}

test('80% 크기 가운데 카드, 큰 닫기 버튼, 뒤 화면은 잠금', async ({ page }) => {
  const zoom = await open(page)
  const screen = page.viewportSize()
  const side = Math.min(screen.width, screen.height) * 0.8
  await expect(async () => {
    const box = await zoom.boundingBox()
    expect(Math.abs(box.width - side)).toBeLessThan(2)
    expect(Math.abs(box.height - side)).toBeLessThan(2)
    expect(Math.abs(box.x + box.width / 2 - screen.width / 2)).toBeLessThan(2)
    expect(Math.abs(box.y + box.height / 2 - screen.height / 2)).toBeLessThan(2)
  }).toPass()
  const close = zoom.getByRole('button', { name: '닫기' })
  await expect(close).toBeFocused()
  expect((await close.boundingBox()).height).toBeGreaterThanOrEqual(56)
  // The face fits inside the card with the button.
  const face = await zoom.locator('.face-detail').boundingBox()
  const card = await zoom.boundingBox()
  expect(face.y + face.height).toBeLessThanOrEqual(card.y + card.height)
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflow)).toBe('hidden')
  // The page behind cannot be tapped (the dialog is modal).
  await page.mouse.wheel(0, 400)
  expect(await page.evaluate(() => scrollY)).toBe(0)
  await close.click()
  await expect(zoom).toHaveCount(0)
  await expect(page.getByRole('button', { name: '표정 크게 보기' })).toBeFocused()
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).overflow)).not.toBe('hidden')
})

test('배경을 누르거나 Escape로도 닫힌다, 카드 안을 누르면 그대로', async ({ page }) => {
  let zoom = await open(page)
  const card = await zoom.boundingBox()
  await page.mouse.click(card.x + card.width / 2, card.y + 20) // on the card
  await expect(zoom).toBeVisible()
  await page.mouse.click(5, 5) // on the backdrop
  await expect(zoom).toHaveCount(0)
  await page.getByRole('button', { name: '표정 크게 보기' }).click()
  zoom = page.getByRole('dialog', { name: '표정 크게 보기' })
  await expect(zoom).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(zoom).toHaveCount(0)
})

test('동작 줄이기에서는 바로 열리고 바로 닫힌다', async ({ browser }, info) => {
  const context = await browser.newContext({ ...info.project.use, reducedMotion: 'reduce' })
  const page = await context.newPage()
  const zoom = await open(page)
  expect(await zoom.evaluate((el) => getComputedStyle(el).transitionDuration)).toBe('0s')
  await zoom.getByRole('button', { name: '닫기' }).click()
  await expect(zoom).toHaveCount(0, { timeout: 100 })
  await context.close()
})
