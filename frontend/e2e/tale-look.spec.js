// Lesson 3 look, in every scene of every tale, at eight screen sizes (iPad landscape and portrait, other tablets,
// a laptop and a phone held sideways; server off):
// - the friend is 80% of its first size on the iPad and the picture's size elsewhere (never more than 1.2 times
//   its iPad share of the height), and it and every standing prop have their feet on the picture's ground (sand
//   or earth, not the water or the stepping stones) and are on the screen, every foot at least 8% of the screen
//   height above its bottom;
// - the friend and every prop stay on their own place in the picture (taleLayout.js), moved only as TaleScene
//   says (off the water or the screen, away from the card) and drawn smaller around the friend on a phone;
// - every prop the story is about is at least as big as the friend's head (but the far-off letter, the acorn lamp,
//   a little narrower than the top block, and the butterfly), the turn leaves' numbers are readable;
// - nothing covers anything else: friend, props, speech bubble, card and the top bar (only the overlaps a scene
//   is about are allowed), and everything stays on the screen;
// - the friend's one-time feeling movement follows the face (none with reduced motion).
import { expect, test } from '@playwright/test'
import { OFFLINE } from './ports.js'
import { FOOT_ROOM, FRIEND_SHARE, GROUND, MOST_FRIEND, PICTURE, STANDING, inPolygon } from '../src/taleLayout.js'
import { boxOverlap, prepare, propOverlaps, seedSession, taleAnchors, taleBoxes, tales, toPicture, topicIds } from './helpers.js'

// The screens: iPad landscape and portrait (where the layout was made), 4:3 tablets, iPad Pro, a laptop and a
// phone held sideways.
const SIZES = [[1180, 820], [820, 1180], [1024, 768], [768, 1024], [1366, 1024], [1024, 1366], [1280, 720], [932, 430]]
const isReference = ([w, h]) => (w === 1180 && h === 820) || (w === 820 && h === 1180)
// A standing prop (its feet on the ground), by its classes as taleBoxes / taleAnchors name it.
const standing = (name) => name === 'friend' || name.split(' ').some((c) => STANDING.includes(c) || c.endsWith('-leaf'))
// How far the friend or a prop may be moved from its own place in the picture, in its own heights.
const MOST_MOVE = 1.5

// Every lesson 3 scene: pages 1-3, the scene, choosing an action, then for each action its result and talk.
const SCENES = [
  ['1장', { phase: 'book', bookPage: 0 }], ['2장', { phase: 'book', bookPage: 1 }], ['3장', { phase: 'book', bookPage: 2 }],
  ['상황', { phase: 'situation' }], ['행동 고르기', { phase: 'act' }],
  ...[0, 1].flatMap((branch) => [
    [`결과 ${branch + 1}`, { phase: 'consequence', branch }],
    [`질문 ${branch + 1}`, { phase: 'question', branch }],
    [`친구 답 ${branch + 1}`, { phase: 'reply', branch, choice: 0 }],
    [`조금 더 ${branch + 1}`, { phase: 'extra', branch, choice: 0 }],
    [`마무리 ${branch + 1}`, { phase: 'ending', branch, choice: 0, extraChoice: 0 }],
    // The other '조금 더' choice: its ending can place a prop elsewhere (화남 구름이 toward the steps).
    [`마무리 ${branch + 1} 다른 말`, { phase: 'ending', branch, choice: 0, extraChoice: 1 }],
  ]),
]

// Overlaps that are the scene itself.
const afterChoice = (a, branch) => a.branch === branch && a.phase !== 'book' && a.phase !== 'situation' && a.phase !== 'act'
function allowedOverlap(topicId, activity) {
  const is = (a, b, x, y) => (a === x && b === y) || (a === y && b === x)
  return (a, b) => is(a, b, 'speech', 'friend') // the bubble's tail points at the friend's head
    || (topicId === 'surprise' && activity.phase === 'book' && activity.bookPage === 1
      && is(a, b, 'tale-leaf', 'tale-butterfly')) // hiding under the leaf
    || (topicId === 'surprise' && afterChoice(activity, 1) && is(a, b, 'tale-flower', 'tale-butterfly')) // on the flower
    || (topicId === 'joy' && afterChoice(activity, 1) && is(a, b, 'tale-postbox', 'tale-plane')) // the letter at the postbox's foot
}

// The friend's height as a share of the screen height: 80% of the first size on the iPad
// (landscape 424px → 339px of 820, portrait 354px → 283px of 1180).
const FRIEND_HEIGHT = { landscape: 339 / 820, portrait: 283 / 1180 }

// The friend's head (its mane, chin to top) is about 42% of the friend picture's height.
const HEAD = 0.42
// A prop is big enough when its longer side (visible part) is at least the head's height. The blocks count
// together as the lighthouse tower or heap. Left out: the stones (scenery, not in the story), the letter flown
// far off to the hills (small: far away), the acorn lamp (sized by its tower, below) and the butterfly (small).
function propSizes(topicId, activity, items) {
  const props = items.filter((item) => item.name !== 'friend' && item.name !== 'speech' && item.width > 0)
  const skip = (item) => ['tale-rocks', 'tale-beacon', 'tale-butterfly'].includes(item.name)
    || (topicId === 'joy' && afterChoice(activity, 0) && item.name === 'tale-plane')
  const tower = props.filter((item) => item.name.startsWith('tale-block'))
  const sizes = props.filter((item) => !skip(item) && !tower.includes(item))
    .map((item) => [item.name, Math.max(item.width, item.height)])
  if (tower.length) {
    const x0 = Math.min(...tower.map((t) => t.x)), x1 = Math.max(...tower.map((t) => t.x + t.width))
    const y0 = Math.min(...tower.map((t) => t.y)), y1 = Math.max(...tower.map((t) => t.y + t.height))
    sizes.push(['블록 탑', Math.max(x1 - x0, y1 - y0)])
  }
  return sizes
}

// The acorn lamp is a little narrower than the top block (80-99% of its width), on the tower and fallen alike:
// both boxes as laid out, before any tilt.
const LAMP_TO_CAP = [0.8, 1]

// The scene the seeded state should show (so every row below really checks its own scene).
function expectedState(activity) {
  if (activity.phase === 'book') return { page: String(activity.bookPage + 1), outcome: null }
  const chosen = afterChoice(activity, activity.branch)
  return { page: '3', outcome: chosen ? String(activity.branch) : null }
}

async function open(page, topicId, activity) {
  await seedSession(page, { topicId, activity })
  await prepare(page)
  await page.goto(OFFLINE)
  await page.getByRole('button', { name: '산책 이어가기' }).click()
  await expect(page.locator('.tale-diorama')).toBeVisible()
  await page.waitForFunction(() => [...document.images].every((image) => image.complete && image.naturalWidth > 0))
}

for (const size of SIZES) for (const topicId of topicIds) {
  const [width, height] = size
  test(`${topicId} ${width}×${height}: 친구는 땅 위에 제 크기로 서고, 소품은 제자리에 머리보다 크며, 친구·소품·말풍선·카드·위 막대가 어느 장면에서도 겹치지 않는다`, async ({ browser }, info) => {
    test.skip(info.project.name !== 'landscape', 'the sizes are set here, once')
    test.setTimeout(300_000)
    const orientation = width > height ? 'landscape' : 'portrait'
    for (const [name, activity] of SCENES) {
      // A fresh context per scene: the seeded session is written only into empty storage.
      const context = await browser.newContext({ ...info.project.use, viewport: { width, height } })
      const page = await context.newPage()
      await open(page, topicId, activity)
      const diorama = page.locator('.tale-diorama')
      const state = expectedState(activity)
      await expect(diorama, name).toHaveAttribute('data-world', topicId)
      await expect(diorama, name).toHaveAttribute('data-page', state.page)
      if (state.outcome === null) await expect(diorama, name).not.toHaveAttribute('data-outcome', /.*/)
      else await expect(diorama, name).toHaveAttribute('data-outcome', state.outcome)

      const screen = await page.evaluate(() => ({ width: innerWidth, height: innerHeight }))
      const cast = await page.locator('.tale-cast').boundingBox()
      if (isReference(size)) expect(cast.height / screen.height, name).toBeCloseTo(FRIEND_HEIGHT[orientation], 2)
      // Elsewhere the picture's size, at most MOST_FRIEND times the iPad share of the screen height.
      const anchors = await taleAnchors(page)
      const castH = anchors.items[0].h
      expect(anchors.ks, name).toBeCloseTo(Math.min(anchors.k, (FRIEND_SHARE[orientation] * MOST_FRIEND * screen.height) / castH), 4)
      expect(Math.abs(cast.height - castH * anchors.ks), `${name}: 친구 키`).toBeLessThan(1.5)

      // Feet on the ground of the picture (the friend and the standing props), and on the screen.
      const feet = await toPicture(page, anchors.items.map((item) => [item.feet[0] - item.shift[0], item.feet[1] - item.shift[1]]))
      const moved = await toPicture(page, anchors.items.map((item) => item.feet))
      const shown = ([u, v]) => [PICTURE[0] - u, v] // the picture is mirrored on screen
      for (const [i, item] of anchors.items.entries()) {
        const [u, v] = shown(moved[i])
        if (standing(item.name)) expect(inPolygon([u, v], GROUND[topicId]), `${name}: ${item.name} 발이 땅 위에 (${Math.round(u)}, ${Math.round(v)})`).toBe(true)
        // Set down on the ground in this scene (구름이 by the slide): moved away from the card it stays on the
        // ground, not in the air or on the water.
        else if (inPolygon(shown(feet[i]), GROUND[topicId])) {
          expect(inPolygon([u, v], GROUND[topicId]), `${name}: ${item.name} 땅에 내려앉은 채로 (${Math.round(u)}, ${Math.round(v)})`).toBe(true)
        }
        expect(item.feet[0] >= 0 && item.feet[0] <= screen.width && item.feet[1] <= screen.height + 1, `${name}: ${item.name} 화면 안`).toBe(true)
        // Never stuck to the bottom: every foot at least FOOT_ROOM (8%) of the screen height above its bottom edge.
        expect(screen.height - item.feet[1], `${name}: ${item.name} 발밑이 화면 아래에서 ${Math.round((1 - item.feet[1] / screen.height) * 100)}%`)
          .toBeGreaterThanOrEqual(screen.height * FOOT_ROOM - 1)
        // Its own place in the picture: where the layout puts it (smaller around the friend's feet when ks < k)…
        const w = item.h * item.aspect
        const ownU = item.name === 'friend' ? anchors.au : item.u + w / 2, ownV = item.v
        const ratio = anchors.ks / anchors.k
        const [eu, ev] = [anchors.au + (ownU - anchors.au) * ratio, anchors.av + (ownV - anchors.av) * ratio]
        const [au, av] = shown(feet[i])
        expect(Math.hypot(au - eu, av - ev), `${name}: ${item.name} 배경 기준점 (${Math.round(au)}, ${Math.round(av)}) / (${Math.round(eu)}, ${Math.round(ev)})`).toBeLessThan(4)
        // …and any move TaleScene made (off the water or the screen, away from the card) stays near it: within
        // MOST_MOVE of its own height, or of the friend's head for a small prop.
        const reach = Math.max(item.h, HEAD * castH)
        expect(Math.hypot(u - eu, v - ev) / reach, `${name}: ${item.name} 제자리에서 옮긴 거리`).toBeLessThan(MOST_MOVE)
        if (isReference(size)) expect(item.shift, `${name}: ${item.name} iPad에서는 옮기지 않음`).toEqual([0, 0])
      }

      const boxes = await taleBoxes(page)
      const head = HEAD * cast.height
      const small = propSizes(topicId, activity, boxes.items).filter(([, size]) => size < head)
      expect(small.map(([prop, size]) => `${prop} ${Math.round(size)}px < 머리 ${Math.round(head)}px`), name).toEqual([])
      if (topicId === 'sad') {
        const [lamp, cap] = await page.evaluate(() => ['.tale-beacon', '.block-cap']
          .map((s) => document.querySelector(s).offsetWidth))
        expect(lamp / cap, `${name}: 도토리 등불 너비 / 맨 위 블록 너비`).toBeGreaterThanOrEqual(LAMP_TO_CAP[0])
        expect(lamp / cap, `${name}: 도토리 등불 너비 / 맨 위 블록 너비`).toBeLessThan(LAMP_TO_CAP[1])
      }
      if (topicId === 'anger' && afterChoice(activity, 1)) {
        const leaves = page.locator('.tale-turn')
        await expect(leaves).toHaveText(['1', '2'])
        for (const size of await leaves.evaluateAll((all) => all.map((el) => parseFloat(getComputedStyle(el).fontSize))))
          expect(size, `${name}: 은행잎 숫자 크기`).toBeGreaterThanOrEqual(24)
      }
      expect(propOverlaps(boxes, allowedOverlap(topicId, activity)), name).toEqual([])
      // Waiting for a decision: on a phone held sideways the 슬픔 tower (or its heap) has no room beside the card,
      // so the card is drawn over it (never the other way round: the card's buttons stay in view).
      // In 슬픔's talk (곁에서 쉬기) the tall talk card reaches the fallen blocks lying flat on the sand (8% above the
      // screen's bottom, no lower): the card may be drawn over their top edge; the lamp and the friend stay clear.
      const talking = ['question', 'reply', 'extra', 'ending'].includes(activity.phase)
      const underCard = (item) => (width === 932 && height === 430 && topicId === 'sad' && /tale-(block|beacon)/.test(item.name))
        || (topicId === 'sad' && talking && afterChoice(activity, 0) && /tale-block/.test(item.name))
      expect(boxes.items.filter((item) => boxOverlap(item, boxes.card) > 1 && !underCard(item)).map((item) => item.name), name).toEqual([])
      expect(await page.evaluate(() => getComputedStyle(document.querySelector('.edu-paper')).zIndex), name).toBe('2')
      const bar = await page.evaluate(() => [...document.querySelectorAll('.journey-progress, .scene-tools')]
        .map((el) => { const r = el.getBoundingClientRect(); return { x: r.left, y: r.top, width: r.width, height: r.height } }))
      expect(boxes.items.filter((item) => bar.some((b) => boxOverlap(item, b) > 1)).map((item) => item.name), name).toEqual([])
      const offScreen = boxes.items.filter((item) => item.x < 0 || item.y < 0
        || item.x + item.width > screen.width || item.y + item.height > screen.height)
      expect(offScreen.map((item) => item.name), name).toEqual([])
      // A bubble for the result line and the reply, and for the friend's own words quoted in the question
      // (슬픔 "속상했어.") after an action that keeps the tale's feeling (곁에서 쉴까?, not 함께 다시 쌓을까?);
      // nowhere else.
      const quotes = activity.phase === 'question' && tales[topicId].talk.ask.includes('“')
        && tales[topicId].actions[activity.branch].expression === topicId
      const speaks = ['consequence', 'reply'].includes(activity.phase) || quotes
      expect(boxes.items.some((item) => item.name === 'speech'), name).toBe(speaks)
      if (quotes) await expect(page.locator('.tale-speech'), name).toHaveText('속상했어.')
      await context.close()
    }
  })
}

// WCAG contrast of a text colour on a background colour (computed rgb strings).
function contrast(fg, bg) {
  const lum = (c) => {
    const [r, g, b] = c.match(/[\d.]+/g).slice(0, 3).map((v) => {
      const s = Number(v) / 255
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
    })
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x)
  return (a + 0.05) / (b + 0.05)
}

test('동화 카드와 말풍선: 불투명한 카드색 바탕에 본문 글자 대비 4.5:1 이상, 친구 말은 말풍선에만', async ({ page }) => {
  await open(page, 'joy', { phase: 'reply', branch: 0, choice: 0 })
  const look = await page.evaluate(() => {
    const css = (el) => getComputedStyle(el)
    const card = document.querySelector('.edu-paper')
    const speech = document.querySelector('.tale-speech')
    const texts = [...card.querySelectorAll('h1, .edu-story, .edu-prompt, .edu-note, p')].filter((el) => el.textContent.trim())
    return {
      cardBg: css(card).backgroundColor, cardImage: css(card).backgroundImage,
      texts: texts.map((el) => [el.textContent.trim().slice(0, 12), css(el).color, css(el).lineHeight, css(el).fontSize, el.tagName]),
      speechBg: css(speech).backgroundColor, speechColor: css(speech).color,
      speechBorder: css(speech).borderTopColor, cardBorder: css(card).borderTopColor,
      speechText: speech.textContent,
      // The friend's turn: its bubble has the action colour's edge (who speaks now).
      action: (() => {
        const probe = document.createElement('i')
        probe.style.color = 'var(--forest-action)'
        card.append(probe)
        const color = css(probe).color
        probe.remove()
        return color
      })(),
    }
  })
  expect(look.cardImage).toBe('none') // plain, opaque card colour
  expect(look.cardBg).toMatch(/^rgb\(/) // no transparency (rgba would be see-through)
  for (const [text, color, lineHeight, fontSize, tag] of look.texts) {
    expect(contrast(color, look.cardBg), text).toBeGreaterThanOrEqual(4.5)
    if (tag !== 'H1') expect(parseFloat(lineHeight) / parseFloat(fontSize), text).toBeGreaterThanOrEqual(1.6) // body text; the title keeps its own
  }
  expect(contrast(look.speechColor, look.speechBg)).toBeGreaterThanOrEqual(4.5)
  expect(look.speechBg).toBe(look.cardBg) // the card's colour
  expect(look.speechBorder).toBe(look.action) // its edge: the friend's turn
  expect(look.speechText).toBe(tales.joy.talk.replies[0]) // no quotation marks
  await expect(page.locator('.edu-paper')).not.toContainText(tales.joy.talk.replies[0]) // not in the card
})

test.describe('감정 몸 움직임', () => {
  test.use({ reducedMotion: 'no-preference' })

  test('결과에서 한 번 움직이고, 같은 표정으로 대화를 이어 가면 다시 움직이지 않는다', async ({ page }) => {
    const talk = tales.joy.talk
    await open(page, 'joy', { phase: 'consequence', branch: 0 })
    const body = page.locator('.tale-cast .edu-character-body')
    await expect(body).toHaveAttribute('data-emote', 'joy')
    await expect(body).toHaveAttribute('data-emote-now', 'true')
    expect(await body.evaluate((el) => getComputedStyle(el).animationName)).toBe('edu-emote-joy')
    // The nod gesture of this scene waits until the movement is done.
    expect(await page.locator('.tale-cast .edu-character-head').evaluate((el) => getComputedStyle(el).animationDelay)).toBe('0.8s')

    await page.getByRole('button', { name: '친구와 대화하기' }).click()
    await expect(body).toHaveAttribute('data-emote', 'joy')
    await expect(body).not.toHaveAttribute('data-emote-now', /.*/) // listening: no new movement
    await page.getByRole('group', { name: '친구에게 보낼 말' }).getByRole('button', { name: talk.choices[0] }).click()
    await expect(page.locator('.tale-cast [data-gesture="nod"]')).toHaveCount(1)
    await expect(body).not.toHaveAttribute('data-emote-now', /.*/) // still joy: not again
  })

  for (const topicId of ['sad', 'joy']) {
    test(`말할 때 입은 지금 표정의 입 모양 (${topicId}: 슬픔은 처진 입, 기쁨만 웃는 입)`, async ({ page }) => {
      await open(page, topicId, { phase: 'consequence', branch: 0 })
      // The talking mouth drawn for this face (shown while the friend talks, activities.css).
      await expect(page.locator('.tale-cast .speaking-mouth')).toHaveAttribute('data-mouth', topicId)
    })
  }

  test('표정이 바뀌는 친구 답에서는 그 감정으로 움직인다', async ({ page }) => {
    // 놀람 동화: the result face is neutral (no movement), the first reply is surprise.
    await open(page, 'surprise', { phase: 'question', branch: 0 })
    const body = page.locator('.tale-cast .edu-character-body')
    await expect(body).not.toHaveAttribute('data-emote', /.*/)
    await page.getByRole('group', { name: '친구에게 보낼 말' }).getByRole('button').first().click()
    await expect(body).toHaveAttribute('data-emote', tales.surprise.talk.replyExpressions[0])
    expect(await body.evaluate((el) => getComputedStyle(el).animationName)).toBe('edu-emote-surprise')
  })
})

test('동작 줄이기에서는 몸이 움직이지 않는다', async ({ page }) => {
  await open(page, 'sad', { phase: 'consequence', branch: 0 })
  expect(await page.locator('.tale-cast .edu-character-body').evaluate((el) => getComputedStyle(el).animationName)).toBe('none')
})

test.describe('감정 몸 움직임 (3장)', () => {
  test.use({ reducedMotion: 'no-preference' })

  test('화남 동화 3장에서 화난 표정이 처음 나올 때 한 번 움직이고, 상황 장면에서는 다시 움직이지 않는다', async ({ page }) => {
    await open(page, 'anger', { phase: 'book', bookPage: 1 })
    const body = page.locator('.tale-cast .edu-character-body')
    await expect(body).not.toHaveAttribute('data-emote', /.*/)
    await page.getByRole('button', { name: '다음 장', exact: true }).click()
    await expect(body).toHaveAttribute('data-emote', 'anger')
    await expect(body).toHaveAttribute('data-emote-now', 'true')
    expect(await body.evaluate((el) => getComputedStyle(el).animationName)).toBe('edu-emote-anger')
    await page.getByRole('button', { name: '장면 살펴보기' }).click()
    await expect(body).toHaveAttribute('data-emote', 'anger')
    await expect(body).not.toHaveAttribute('data-emote-now', /.*/)
  })
})
