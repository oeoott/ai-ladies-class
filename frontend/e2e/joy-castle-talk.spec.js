import { expect, test } from '@playwright/test'
import { BACKEND, ONLINE } from './ports.js'
import { friendLine, newDeviceId, planVoice, prepare, seedSession, startWalk } from './helpers.js'

test('블록 성에서 주제 밖의 말은 다시 묻고 응원과 기분에는 생성 답을 보여 준다', async ({ page, request }) => {
  const deviceId = newDeviceId()
  const walkId = await startWalk(request, { deviceId, topicId: 'joy' })
  await seedSession(page, { topicId: 'joy', walkId, deviceId, activity: { joyScreen: 3 } })
  await prepare(page)
  const turns = []
  const replies = [
    { fallback_to_picture: true, off_topic: true },
    { reply: '천천히 하라고 말해 줘서 힘이 나!', expression: 'joy', finished: false, resolved_by: 'llm' },
    { reply: '성이 완성돼도 슬플 수 있어.', expression: 'sad', finished: true, resolved_by: 'llm' },
  ]
  await page.route(BACKEND + '/conversations/*/turn', async (route) => {
    turns.push({ url: route.request().url(), text: route.request().postDataJSON().text })
    await route.fulfill({ json: replies[turns.length - 1] })
  })
  await page.goto(ONLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  const board = page.getByRole('region', { name: '블록 성 쌓기' })
  const sentences = ['오늘 저녁은 뭐야?', '천천히 올리면 돼!', '나는 조금 슬퍼.']
  async function speak(text) {
    await planVoice(page, { transcript: text })
    await board.getByRole('button', { name: '말로 답하기' }).click()
    await expect(board.locator('.edu-talk-words')).toContainText(text)
    await board.getByRole('button', { name: '다 말했어요' }).click()
  }
  async function expectReply(text) {
    await expect.poll(async () => (await friendLine(page).textContent())?.replace(/\s/g, '')).toBe(text.replace(/\s/g, ''))
  }
  await speak(sentences[0])
  await expect(friendLine(page)).toHaveText('다시 한 번 말해 줄래?')
  await expect(board).toHaveAttribute('data-joy-screen', '3')
  await speak(sentences[1])
  await expectReply(replies[1].reply)
  await expect(board).toHaveAttribute('data-joy-screen', '4')
  await speak(sentences[2])
  await expectReply(replies[2].reply)
  await expect(board.locator('.tale-cast [data-feeling]')).toHaveAttribute('data-feeling', 'sad')
  await expect(board).toHaveAttribute('data-joy-screen', '5')
  expect(turns.map(({ text }) => text)).toEqual(sentences)
  expect(new Set(turns.map(({ url }) => url)).size).toBe(1)
})
