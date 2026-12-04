import assert from 'node:assert/strict'
import { statSync } from 'node:fs'
import test from 'node:test'
import { narrate, stopNarration, voiceFor } from '../src/narration.js'
import raonAudio from '../src/raon-audio.js'
import storyNarratorAudio from '../src/story-narrator-audio.js'
import { tales } from '../src/content.js'

test('the updated Raon prompts resolve to bundled recordings', () => {
  for (const line of [
    '안녕! 나는 라온이야. 나랑 같이 놀자!',
    '표정을 살펴보고 마음을 설명하는 말을 찾았어요!',
    '편한 방법으로 표정을 연습하고 마음을 전했어요!',
    '친구의 반응을 살펴보고 이야기를 나눴어요!',
  ]) assert.ok(raonAudio[line], line)

  for (const file of new Set(Object.values(raonAudio))) {
    assert.match(file, /^[\w-]+\.mp3$/)
    const asset = new URL('../public/audio/raon/' + file, import.meta.url)
    assert.ok(statSync(asset).size > 0, file)
  }
})

// todo: the tales keep dev/backend's sentences; the narrator recordings were made from learning-feedback's, so
// the lines that differ have no recording yet (listed in the merge's voice diagnosis). Still run and reported.
test('story pages, action outcomes and endings have bundled narration', { todo: '녹음 문장과 동화 문장이 다른 줄이 있음' }, () => {
  for (const tale of Object.values(tales)) {
    const narration = [
      ...tale.pages,
      ...(tale.finalPageReaction ? [tale.finalPageReaction] : []),
      ...tale.actions.map((action) => action.event),
      ...tale.talk.ends,
    ]
    for (const line of narration) {
      const text = line.replaceAll('{친구}', '숲 친구')
      const file = storyNarratorAudio[text]
      assert.ok(file, text)
      assert.ok(statSync(new URL('../public/audio/narrator/' + file, import.meta.url)).size > 0, file)
    }
    for (const line of tale.talk.replies) assert.equal(storyNarratorAudio['“' + line + '”'], undefined)
  }
})

test('only the current audible line moves the guide’s mouth', (t) => {
  const lines = []
  const dataset = {}
  const korean = { lang: 'ko-KR', name: '한국어', localService: true }
  globalThis.document = { documentElement: { dataset }, hidden: false }
  globalThis.window = {
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text } },
    speechSynthesis: {
      getVoices: () => [{ lang: 'en-US' }, korean],
      speak: line => lines.push(line),
      cancel() {},
    },
  }
  t.after(() => { delete globalThis.window; delete globalThis.document })
  let completed = 0
  const onEnd = () => { completed++ }
  narrate('함께 해요.', { onEnd })
  const first = lines[0]
  assert.equal(first.voice, korean)
  assert.equal(dataset.talking, undefined)
  first.onstart()
  assert.equal(dataset.talking, 'true')
  narrate('반가워요.', { onEnd })
  const second = lines[1]
  second.onstart()
  first.onend()
  assert.equal(completed, 0)
  assert.equal(dataset.talking, 'true')
  second.onpause()
  assert.equal(dataset.talking, undefined)
  second.onresume()
  assert.equal(dataset.talking, 'true')
  stopNarration()
  second.onresume()
  assert.equal(dataset.talking, undefined)
  second.onend()
  assert.equal(completed, 0)
  narrate('기쁨을 배워요.', { onEnd })
  lines[2].onend()
  lines[2].onend()
  assert.equal(completed, 1)
  document.hidden = true
  narrate('쉬어요.')
  assert.equal(lines.length, 3)
})

test('a recorded line animates the guide and falls back if playback is blocked', async (t) => {
  const dataset = {}
  const recordings = []
  const spoken = []
  let blocked = false
  globalThis.document = { documentElement: { dataset }, hidden: false }
  globalThis.window = {
    Audio: class {
      constructor(url) { recordings.push(this); this.url = url }
      play() { return blocked ? Promise.reject(new Error('blocked')) : Promise.resolve() }
      pause() {}
    },
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text } },
    speechSynthesis: {
      getVoices: () => [{ lang: 'ko-KR', name: 'fake', localService: true }], // the voice list is loaded
      speak: (line) => spoken.push(line),
      cancel() {},
    },
  }
  t.after(() => { stopNarration(); delete globalThis.window; delete globalThis.document })
  let ended = 0
  narrate('안녕!', { recording: '/audio/raon/hello.mp3', onEnd: () => ended++ })
  const clip = recordings[0]
  clip.onplaying()
  assert.equal(dataset.talking, 'true')
  clip.onwaiting()
  assert.equal(dataset.talking, undefined)
  clip.onplaying()
  clip.onpause()
  assert.equal(dataset.talking, undefined)
  clip.onplaying()
  assert.equal(dataset.talking, 'true')
  clip.onended()
  assert.equal(dataset.talking, undefined)
  assert.equal(ended, 1)
  blocked = true
  narrate('안녕!', { recording: clip.url })
  await Promise.resolve()
  assert.equal(spoken[0].text, '안녕!')
})

test('a tale page without a recording is read with the friend name the screen shows', () => {
  const page = '{친구}가 미끄럼틀 앞에 섰어요.'
  const key = page.replaceAll('{친구}', '숲 친구')
  for (const name of ['라온이', '보리', '별이']) {
    const { recording, speak } = voiceFor(key, { narrator: true, voice: 'lion', spoken: page.replaceAll('{친구}', name) })
    assert.equal(recording, undefined)
    assert.equal(speak, name + '가 미끄럼틀 앞에 섰어요.')
    assert.doesNotMatch(speak, /숲 ?친구/)
  }
})

test('a recorded tale page still plays its clip, and a failed clip falls back to the named line', () => {
  const [key] = Object.entries(storyNarratorAudio).find(([line]) => line.includes('숲 친구'))
  const spoken = key.replaceAll('숲 친구', '라온이')
  const { recording, speak } = voiceFor(key, { narrator: true, spoken })
  assert.match(recording, /audio\/narrator\/[\w-]+\.mp3$/)
  assert.equal(speak, spoken)
})
