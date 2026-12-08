// Shared steps for the browser tests.
// Read the shared emotions and tales so edits to their script do not break these helpers.
import { readFileSync } from 'node:fs'
import { expect } from '@playwright/test'
import { BACKEND } from './ports.js'

const content = (name) => JSON.parse(readFileSync(new URL(`../../backend/app/content/${name}`, import.meta.url), 'utf8'))
export const emotions = content('emotions.json')
export const tales = content('tales.json')
export const topicIds = Object.keys(emotions)

export const PIN = '2580'
export const STORAGE_KEY = 'maeum-forest.walk.v1'
export const DEVICE_KEY = 'maeum-forest.child-id.v1'
export const GUARDIAN_KEY = 'maeum-forest.guardian.v1'

// Korean date, as the app (Asia/Seoul in the test browser) and the backend count days.
export const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul' }).format(new Date())

// '라온과', '보리와': the talk title is '<friend>와/과 나누는 이야기'.
export function withFriend(name) {
  const code = name.charCodeAt(name.length - 1) - 0xac00
  return name + (code >= 0 && code < 11172 && code % 28 !== 0 ? '과' : '와')
}
export const talkTitle = (name = '라온') => withFriend(name) + ' 나누는 이야기'
// Talk questions name the friend with {친구} (라온 → 라온이), as the screen shows them.
export const named = (text, familiar = '라온이') => text.replaceAll('{친구}', familiar)

// --- Fakes installed before the app loads ---
// Narration: recordings and the speech voice "finish" at once, so the scenes that move on after the
// narration (emotion introductions) do so after their usual 2 second hold, not after a real recording.
// Speech recognition: an on-device recogniser (available() and processLocally, as voiceSupported() needs).
// Each start() takes the next plan from window.__voicePlan: { transcript } or { error }, with optional delay.
function installFakes({ voice }) {
  class FakeAudio {
    constructor(src) { this.src = src }
    play() {
      setTimeout(() => { this.onplaying?.(); setTimeout(() => this.onended?.(), 20) }, 10)
      return Promise.resolve()
    }
    pause() {}
  }
  window.Audio = FakeAudio
  Object.defineProperty(window, 'speechSynthesis', {
    configurable: true,
    value: {
      speak(line) { setTimeout(() => { line.onstart?.(); setTimeout(() => line.onend?.(), 20) }, 10) },
      cancel() {},
      getVoices: () => [],
    },
  })
  if (!voice) {
    delete window.SpeechRecognition
    delete window.webkitSpeechRecognition
    return
  }
  window.__voicePlan = []
  window.__voiceStarts = 0
  class FakeRecognition {
    static available() { return Promise.resolve('available') }
    start() {
      window.__voiceStarts += 1
      const plan = window.__voicePlan.shift() || { error: 'no-speech' }
      setTimeout(() => {
        this.onstart?.()
        setTimeout(() => {
          if (plan.transcript) this.onresult?.({ resultIndex: 0, results: [[{ transcript: plan.transcript }]] })
          else this.onerror?.({ error: plan.error })
        }, plan.delay ?? 50)
      }, 10)
    }
    abort() {}
    stop() {}
  }
  FakeRecognition.prototype.processLocally = false
  window.SpeechRecognition = FakeRecognition
  delete window.webkitSpeechRecognition
}

export async function prepare(page, { voice = true } = {}) {
  await page.addInitScript(installFakes, { voice })
}

// The next recognised sentence(s) or failure for '말로 답하기'.
export async function planVoice(page, ...plans) {
  await page.evaluate((list) => window.__voicePlan.push(...list), plans)
}

// --- Seeded state: start a test at a later scene without walking there again ---
// Written only when nothing is stored, so a reload keeps what the app saved.
export async function seedSession(page, { topicId, activity, walkId = null, deviceId = null, level = 'basic', step = 2, review = false }) {
  const session = {
    version: 1, day: today(), topicId, reviewTopicId: review ? topicId : null, reviewReturn: null, page: 'lesson',
    friendId: 'lion', cardPortrait: 'boy', friendCharm: null, friendHeadwear: null, friendNickname: '',
    onboarded: true, level, step, placement: null, activity: { step, topic: topicId, ...activity },
    retestReturn: null, walkId, records: review ? [{ date: today(), topic: emotions[topicId].label }] : [],
  }
  await page.addInitScript(({ key, value, deviceKey, device }) => {
    if (localStorage.getItem(key)) return
    localStorage.setItem(key, value)
    if (device) localStorage.setItem(deviceKey, device)
  }, { key: STORAGE_KEY, value: JSON.stringify(session), deviceKey: DEVICE_KEY, device: deviceId })
}

export const newDeviceId = () => 'device-' + crypto.randomUUID()

// A walk on the backend for a device child (what the app does when a lesson starts).
export async function startWalk(request, { deviceId, topicId }) {
  const response = await request.post(BACKEND + '/walks', {
    data: { child_id: deviceId, topic_id: topicId, level: 'basic', day: today() },
  })
  expect(response.ok()).toBeTruthy()
  return (await response.json()).id
}

export async function readStored(page, key) {
  return page.evaluate((k) => JSON.parse(localStorage.getItem(k) || 'null'), key)
}

// --- Walking through the app with taps, as a child and a guardian would ---
const button = (page, name) => page.getByRole('button', { name, exact: true })
const heading = (page, name) => page.getByRole('heading', { name, exact: true })
const dialog = (page, name) => page.getByRole('dialog', { name })

// First visit: parent email, guardian PIN, then precheck.
export async function onboard(page, { email = 'parent@example.com' } = {}) {
  await button(page, '시작하기').click()
  await button(dialog(page, '보호자 로그인'), '계정 없이 시작하기').click()
  const signup = dialog(page, '이메일 입력')
  await signup.getByRole('textbox', { name: '이메일', exact: true }).fill(email)
  await signup.getByRole('button', { name: '다음' }).click()
  await submitGuardianPin(page)
  await completePrecheck(page)
}

export async function completePrecheck(page) {
  const precheck = page.locator('dialog.precheck-form')
  const next = button(precheck, '다음 질문')
  await expect(precheck).toBeVisible()
  await expect(precheck.getByText('16문항', { exact: true })).toBeVisible()
  await button(precheck, '질문 시작하기').click()
  await expect(next).toBeDisabled()
  await precheck.getByText('간단한 단어를 읽을 수 있어요.', { exact: true }).click()
  await next.click()
  await expect(next).toBeDisabled()
  const minutes = precheck.getByRole('spinbutton')
  await minutes.fill('0')
  await expect(next).toBeDisabled()
  await button(precheck, '10분').click()
  await expect(minutes).toHaveValue('10')
  await expect(button(precheck, '10분')).toHaveAttribute('aria-pressed', 'true')
  const unknown = precheck.getByRole('checkbox', { name: '잘 모르겠어요', exact: true })
  await unknown.check()
  await expect(button(precheck, '10분')).toHaveAttribute('aria-pressed', 'false')
  await button(precheck, '10분').click()
  await expect(unknown).not.toBeChecked()
  await expect(minutes).toHaveValue('10')
  await next.click()
  await expect(next).toBeDisabled()
  await precheck.getByText('간단한 문장으로 표현할 수 있어요.', { exact: true }).click()
  await next.click()
  await expect(next).toBeDisabled()
  const discomfort = precheck.getByRole('textbox')
  await discomfort.fill('큰 소리')
  await button(precheck, '이전').click()
  await expect(precheck.getByRole('radio', { name: '간단한 문장으로 표현할 수 있어요.' })).toBeChecked()
  await next.click()
  await expect(discomfort).toHaveValue('큰 소리')
  await precheck.getByRole('checkbox', { name: '특별히 없어요', exact: true }).check()
  await expect(discomfort).toHaveValue('')
  await next.click()
  for (const [index, score] of ['5점', '5점', '5점', '5점', '1점', '1점', '1점', '1점',
    '잘 모르겠어요', '3점', '3점', '3점'].entries()) {
    const action = index === 11 ? button(precheck, '결과보기') : next
    await expect(action).toBeDisabled()
    await precheck.getByRole(score === '잘 모르겠어요' ? 'checkbox' : 'radio', { name: score, exact: true }).check()
    await action.click()
  }
  await expect(heading(precheck, '아이에게 맞는 학습을 준비하고 있어요')).toBeVisible()
  await expect(heading(precheck, '진단 결과')).toBeVisible()
  await expect(precheck.getByRole('img', { name: '레벨 3' })).toBeVisible()
  await expect(precheck.getByRole('img', { name: '레벨 1' })).toBeVisible()
  await expect(precheck.locator('.adventure-results dd').nth(2)).toHaveText('미확인')
  await expect(precheck.getByText('예시 학습 레벨')).toHaveCount(0)
  await button(precheck, '함께할 캐릭터 선택하기').click()
  await expect(button(precheck, '이 친구로 할래요')).toBeDisabled()
  await precheck.locator('label.adventure-friend').filter({ has: page.getByRole('radio', { name: '보리', exact: true }) }).click()
  await button(precheck, '이 친구로 할래요').click()
  await expect(precheck.locator('.adventure-nametag')).toHaveText('보리')
  await button(precheck, '이름 바꾸기').click()
  await precheck.getByRole('textbox', { name: '친구 이름' }).fill('  산들  ')
  await precheck.getByRole('textbox', { name: '친구 이름' }).press('Enter')
  await expect(precheck.locator('.adventure-nametag')).toHaveText('산들')
  const hat = button(precheck.getByRole('group', { name: '머리 장식' }), '하늘색 모자')
  const charm = button(precheck.getByRole('group', { name: '가방 장식' }), '별')
  await hat.click()
  await expect(hat).toHaveAttribute('aria-pressed', 'true')
  await precheck.getByRole('tab', { name: '가방 장식' }).click()
  await charm.click()
  await expect(charm).toHaveAttribute('aria-pressed', 'true')
  await expect(precheck.locator('.adventure-preview [data-headwear="sky-hat"]')).toBeVisible()
  await expect(precheck.locator('.adventure-preview [data-charm="star"]')).toBeVisible()
  await button(precheck, '이전').click()
  await expect(precheck.getByRole('radio', { name: '보리' })).toBeChecked()
  await button(precheck, '이 친구로 할래요').click()
  await precheck.getByRole('tab', { name: '머리 장식' }).click()
  await expect(hat).toHaveAttribute('aria-pressed', 'true')
  await precheck.getByRole('tab', { name: '가방 장식' }).click()
  await expect(charm).toHaveAttribute('aria-pressed', 'true')
  await button(precheck, '산책 시작하기').click()
  await expect(precheck).toHaveCount(0)
  await expect.poll(() => readStored(page, STORAGE_KEY)).toMatchObject({
    page: 'lesson', friendId: 'rabbit', friendHeadwear: 'sky-hat', friendCharm: 'star', friendNickname: '산들',
  })
}

// Lesson 1. basic: one wrong word, then the right one. expand: the word and its similar word.
export async function emotionLesson(page, topicId, level, { tryWrong = true } = {}) {
  const e = emotions[topicId]
  const p = e.practice
  await expect(heading(page, p.beforeTitle)).toBeVisible({ timeout: 20_000 })
  await button(page, p.action).click()
  await expect(heading(page, p.afterTitle)).toBeVisible()
  await button(page, '표정 살펴보기').click()
  await expect(heading(page, p.cueQuestion)).toBeVisible()
  await button(page, p.target).click()
  await expect(heading(page, '딩동댕! 맞았어요!')).toBeVisible()
  await button(page, '마음 낱말 고르기').click()
  if (topicId === 'surprise') {
    await expect(heading(page, '나비가 갑자기 날아왔어요')).toBeVisible()
    await button(page, '또 다른 마음 살펴보기').click()
    await expect(page.getByText(/두려움일 수 있어요/)).toBeVisible()
    await button(page, '마음 낱말 고르기').click()
  }
  await expect(heading(page, '어떤 마음일까요?')).toBeVisible()
  if (level === 'expand') {
    await button(page, e.word).click()
    await page.getByRole('button', { name: e.kin }).click()
    await button(page, '선택 확인하기').click()
  } else {
    if (tryWrong) {
      await button(page, e.opposite).click()
      await expect(heading(page, '어떤 마음일까요?')).toBeVisible()
      await expect(page.locator('.edu-quiz-hint')).toContainText(p.example)
      await button(page, '단서 하나 더 보기').click()
      await expect(page.locator('.edu-quiz-hint')).toContainText(e.clue)
    }
    await button(page, e.word).click()
  }
  await expect(heading(page, '딩동댕! 맞았어요!')).toBeVisible()
  await button(page, '감정 탐색 마치기').click()
  await expect(heading(page, '감정 탐색을 마쳤어요')).toBeVisible()
  await expect(page.getByText('표정을 살펴보고 마음을 설명하는 말을 찾았어요!')).toBeVisible()
  await button(page, '다음으로').click()
}

// Lesson 2. camera: turn the fake camera on before finishing.
export async function mirrorLesson(page, topicId, { camera = false } = {}) {
  const way = emotions[topicId].practice.expression[0]
  await expect(heading(page, '표정을 따라 해 봐요')).toBeVisible()
  if (camera) {
    await button(page, '카메라로 내 모습 보기').click()
    await expect(button(page, '카메라 끄기')).toBeVisible({ timeout: 15_000 })
  }
  await button(page, '표정 연습 마쳤어요').click()
  await expect(heading(page, '내 마음을 전해 봐요')).toBeVisible()
  await button(page, way.action).click()
  await button(page, '친구의 답 보기').click()
  await expect(heading(page, '친구가 이렇게 답했어요')).toBeVisible()
  await expect(page.getByText(way.answer)).toBeVisible()
  await button(page, '연습 마치기').click()
  await expect(heading(page, '표정 거울을 마쳤어요')).toBeVisible()
  await button(page, '다음으로').click()
}

// Lesson 3 up to the talk question: three pages, the scene, one action and its result.
export async function storyToTalk(page, topicId, branch = 0) {
  const tale = tales[topicId]
  await expect(heading(page, tale.title)).toBeVisible()
  await button(page, '다음 장').click()
  await button(page, '다음 장').click()
  if (tale.finalPageReaction) await button(page, '다음 문장').click()
  await button(page, '장면 살펴보기').click()
  await expect(heading(page, tale.situation)).toBeVisible()
  const bodySignal = button(page, '몸짓')
  await bodySignal.click()
  await expect(bodySignal).toHaveAttribute('aria-pressed', 'true')
  await button(page, '내가 해 보기').click()
  await expect(heading(page, '이때 어떻게 할까요?')).toBeVisible()
  await button(page, tale.actions[branch].label).click()
  await expect(heading(page, tale.actions[branch].title)).toBeVisible()
  await button(page, '친구와 대화하기').click()
  await expect(heading(page, talkTitle())).toBeVisible()
}

export const replyButtons = (page) => page.getByRole('group', { name: '친구에게 보낼 말' }).getByRole('button')
export const replyButton = (page, text) => page.getByRole('group', { name: '친구에게 보낼 말' }).getByRole('button', { name: text, exact: true })
// The friend's words (an action's result line, the friend's reply): the speech bubble by the friend.
export const friendLine = (page) => page.locator('.tale-speech')
// Narration in the card (the ending of the talk).
export const storyLine = (page) => page.locator('.edu-story[role="status"]')
// My bubble at the bottom of the talk card: the child's words as said (saidText), one turn at a time.
export const saidNote = (page) => page.locator('.edu-talk-mine:not(.is-empty) .edu-talk-words')
export const saidText = (words) => words
// The talk's note under my bubble (생각하고 있어요, what to do after a failed answer).
export const voiceNote = (page) => page.locator('.edu-talk-note')
export const friendFace = (page) => page.locator('.tale-cast [data-feeling][data-gesture]')

// After the talk's first reply: one more line, then the ending and the sticker board.
// atEnding: steps on the ending screen before 동화 놀이 마치기 (e.g. 다른 상황에서도 해 보기).
export async function finishTalk(page, topicId, extraChoice = 0, atEnding = null) {
  const talk = tales[topicId].talk
  // The friend's reply is read, then the next question follows on the same screen.
  await expect(page.locator('.edu-prompt')).toHaveText(named(talk.again))
  await replyButton(page, talk.extra[extraChoice]).click()
  await expect(heading(page, '이야기를 마쳤어요')).toBeVisible()
  await expect(storyLine(page)).toHaveText(talk.ends[extraChoice])
  await atEnding?.()
  await button(page, '동화 놀이 마치기').click()
  await expect(heading(page, '동화 놀이를 마쳤어요')).toBeVisible()
  await expect(page.getByText('친구의 반응을 살펴보고 이야기를 나눴어요!')).toBeVisible()
  await button(page, '스티커판 보기').click()
  await expect(heading(page, '두들 스티커판')).toBeVisible()
}

// Guardian menu behind the PIN.
export async function openGuardian(page) {
  await page.getByRole('button', { name: '보호자', exact: true }).click()
  await submitGuardianPin(page)
  await expect(dialog(page, '보호자 설정')).toBeVisible()
}

export async function submitGuardianPin(page) {
  const gate = dialog(page, '보호자 비밀번호')
  await expect(gate).toBeVisible()
  if (await gate.getByLabel('비밀번호 한 번 더').isVisible()) {
    await gate.getByLabel('새 비밀번호 (숫자 4자리)').fill(PIN)
    await gate.getByLabel('비밀번호 한 번 더').fill(PIN)
    await button(gate, '비밀번호 저장').click()
  } else {
    await gate.getByLabel('비밀번호 (숫자 4자리)', { exact: true }).fill(PIN)
    await button(gate, '열기').click()
  }
}

// --- Lesson 3 layout: where the friend, each prop and the card are drawn ---
// Boxes are the visible (non-transparent) part of each picture on screen, not the element's box:
// every prop and the friend picture has transparent margins. Hidden props (opacity 0 / display none) are left out.
export async function taleBoxes(page) {
  return page.evaluate(async () => {
    const opaque = new Map()
    async function alphaBox(url) { // [x0, y0, x1, y1] as fractions of the picture
      if (opaque.has(url)) return opaque.get(url)
      const img = new Image()
      img.src = url
      await img.decode()
      const c = document.createElement('canvas')
      c.width = img.naturalWidth
      c.height = img.naturalHeight
      const g = c.getContext('2d')
      g.drawImage(img, 0, 0)
      const { data } = g.getImageData(0, 0, c.width, c.height)
      let x0 = c.width, y0 = c.height, x1 = 0, y1 = 0
      for (let y = 0; y < c.height; y += 2) {
        for (let x = 0; x < c.width; x += 2) {
          if (data[(y * c.width + x) * 4 + 3] > 24) {
            if (x < x0) x0 = x
            if (x > x1) x1 = x
            if (y < y0) y0 = y
            if (y > y1) y1 = y
          }
        }
      }
      const box = [x0 / c.width, y0 / c.height, (x1 + 2) / c.width, (y1 + 2) / c.height]
      opaque.set(url, { box, w: img.naturalWidth, h: img.naturalHeight })
      return opaque.get(url)
    }
    const rect = (r) => ({ x: r.left, y: r.top, width: r.width, height: r.height })
    // The drawn part of a background picture inside an element (size contain or 100% 100%, any position),
    // mapped onto the element's on-screen box (which includes its transforms).
    async function drawn(el) {
      const cs = getComputedStyle(el)
      const screen = el.getBoundingClientRect()
      const url = (cs.backgroundImage.match(/url\("?(.*?)"?\)/) || [])[1]
      if (!url) return rect(screen)
      const { box, w, h } = await alphaBox(url)
      const W = el.offsetWidth, H = el.offsetHeight
      let dw = W, dh = H
      if (cs.backgroundSize === 'contain') {
        const s = Math.min(W / w, H / h)
        dw = w * s
        dh = h * s
      }
      const [px, py] = cs.backgroundPosition.split(' ').map((v) => (v.endsWith('%') ? parseFloat(v) / 100 : 0.5))
      const ox = (W - dw) * px, oy = (H - dh) * py
      const fx0 = (ox + box[0] * dw) / W, fx1 = (ox + box[2] * dw) / W
      const fy0 = (oy + box[1] * dh) / H, fy1 = (oy + box[3] * dh) / H
      return { x: screen.left + fx0 * screen.width, y: screen.top + fy0 * screen.height,
        width: (fx1 - fx0) * screen.width, height: (fy1 - fy0) * screen.height }
    }
    const items = []
    const head = document.querySelector('.tale-cast .edu-character-head')
    const friendImage = document.querySelector('.tale-cast image')
    const { box } = await alphaBox(friendImage.href.baseVal)
    // The friend's picture as drawn (with the bowed head pressed down): its copies in the friend's own svg, not
    // the face patches (their own small svgs) or the raised paw (a clipped piece of it). The head group itself
    // is no measure: it holds those patches, which reach past the picture.
    const portrait = head.closest('svg')
    const copies = [...head.querySelectorAll(`use[href="#${friendImage.id}"]`)]
      .filter((use) => use.parentElement.closest('svg') === portrait && !use.closest('.edu-character-paw'))
      .map((use) => use.getBoundingClientRect())
    const f = { left: Math.min(...copies.map((r) => r.left)), top: Math.min(...copies.map((r) => r.top)) }
    f.width = Math.max(...copies.map((r) => r.right)) - f.left
    f.height = Math.max(...copies.map((r) => r.bottom)) - f.top
    // Only what shows: the friend's svg clips its picture to the cast box.
    const clip = portrait.getBoundingClientRect()
    const fx0 = Math.max(clip.left, f.left + box[0] * f.width), fx1 = Math.min(clip.right, f.left + box[2] * f.width)
    const fy0 = Math.max(clip.top, f.top + box[1] * f.height), fy1 = Math.min(clip.bottom, f.top + box[3] * f.height)
    items.push({ name: 'friend', x: fx0, y: fy0, width: fx1 - fx0, height: fy1 - fy0 })
    for (const el of document.querySelectorAll('.tale-props > span')) {
      const cs = getComputedStyle(el)
      if (cs.display === 'none' || Number(cs.opacity) === 0 || el.offsetWidth === 0) continue
      items.push({ name: [...el.classList].filter((c) => c !== 'tale-turn').join(' '), ...(await drawn(el)) })
    }
    // The friend's speech bubble, with its tail below it (::before, 18px).
    const speech = document.querySelector('.tale-speech')
    if (speech) {
      const r = speech.getBoundingClientRect()
      items.push({ name: 'speech', x: r.left, y: r.top, width: r.width, height: r.height + 18 })
    }
    return { card: rect(document.querySelector('.edu-paper').getBoundingClientRect()), items }
  })
}

// Screen point → the tale picture's own pixels (its 1536×1024 file), through object-fit: cover, object-position
// and the mirror/zoom transform of .tale-landscape. For checking that a prop stays on its place in the picture.
export async function toPicture(page, points) {
  return page.evaluate((points) => {
    const img = document.querySelector('.tale-landscape')
    const cs = getComputedStyle(img)
    const W = img.offsetWidth, H = img.offsetHeight, nw = img.naturalWidth, nh = img.naturalHeight
    const s = Math.max(W / nw, H / nh)
    const [px, py] = cs.objectPosition.split(' ').map((v) => parseFloat(v) / 100)
    const ox = (W - nw * s) * px, oy = (H - nh * s) * py
    const [cx, cy] = cs.transformOrigin.split(' ').map(parseFloat)
    const m = new DOMMatrix(cs.transform === 'none' ? undefined : cs.transform)
    // Element-local point p maps to: offset + origin + m·(p − origin). Invert that.
    const r = img.offsetParent ? img.offsetParent.getBoundingClientRect() : { left: 0, top: 0 }
    const inv = m.inverse()
    return points.map(([x, y]) => {
      const lx = x - r.left - img.offsetLeft - cx, ly = y - r.top - img.offsetTop - cy
      const p = inv.transformPoint(new DOMPoint(lx, ly))
      return [(p.x + cx - ox) / s, (p.y + cy - oy) / s]
    })
  }, points)
}

// The friend and each shown prop as laid out (before tilts): its feet (middle of its bottom edge, screen px), its
// own place in picture pixels (--u, --v, --h, aspect; the friend's --cast-*), the shift TaleScene gave it
// (--shift-x/y: off the water or the screen, or away from the card) and the scene's --pic-k / --pic-ks.
export async function taleAnchors(page) {
  return page.evaluate(() => {
    const scene = document.querySelector('.immersive-scene')
    const sceneCss = getComputedStyle(scene)
    const num = (css, name) => parseFloat(css.getPropertyValue(name)) || 0
    const own = getComputedStyle(document.querySelector('.tale-diorama'))
    const frame = { k: num(sceneCss, '--pic-k'), ks: num(sceneCss, '--pic-ks') }
    const origin = scene.getBoundingClientRect()
    const items = []
    const cast = document.querySelector('.tale-cast')
    const castCss = getComputedStyle(cast)
    items.push({ name: 'friend', feet: [origin.left + cast.offsetLeft + cast.offsetWidth / 2, origin.top + cast.offsetTop + cast.offsetHeight],
      u: num(own, '--cast-u'), v: num(own, '--cast-v'), h: num(own, '--cast-h'), aspect: 252 / 317,
      shift: [num(castCss, '--shift-x'), num(castCss, '--shift-y')], height: cast.offsetHeight })
    const props = document.querySelector('.tale-props')
    for (const el of props.children) {
      const css = getComputedStyle(el)
      if (css.display === 'none' || Number(css.opacity) === 0 || el.offsetWidth === 0) continue
      items.push({ name: [...el.classList].filter((c) => c !== 'tale-turn').join(' '),
        feet: [origin.left + el.offsetLeft + el.offsetWidth / 2, origin.top + el.offsetTop + el.offsetHeight],
        u: num(css, '--u'), v: num(css, '--v'), h: num(css, '--h'), aspect: parseFloat(css.aspectRatio) || 1,
        shift: [num(css, '--shift-x'), num(css, '--shift-y')], height: el.offsetHeight })
    }
    return { ...frame, au: num(own, '--cast-u') + num(own, '--cast-h') * 252 / 317 / 2, av: num(own, '--cast-v'), items }
  })
}

export const boxOverlap = (a, b) => Math.max(0, Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x))
  * Math.max(0, Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y))

// Overlapping pairs (area > 1px²) among the friend and the props.
export function propOverlaps({ items }, allowed = () => false) {
  const pairs = []
  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      const area = boxOverlap(items[i], items[j])
      if (area > 1 && !allowed(items[i].name, items[j].name)) pairs.push(`${items[i].name} × ${items[j].name}: ${Math.round(area)}`)
    }
  }
  return pairs
}
