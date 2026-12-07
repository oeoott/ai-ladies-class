import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Portrait, animalKind, answerClass, talkThinking } from './Activities.jsx'
import { useNarration } from './narration.js'
import { voices } from './voiceSsml.js'
import { TaleScene } from './ForestTale.jsx'
import { StoryVoice, voiceSupported } from './StoryVoice.jsx'
import { Icon } from './PanelIcon.jsx'
import { api } from './api.js'
import { FACES } from './storyTalk.js'

// 기쁨 동화: 블록 성 쌓기 (lesson 3 for joy), on the tale layout: the room picture fills the screen, the friend
// stands on its rug with the castle beside it and speaks in its bubble; the tale card holds the buttons. Six screens: 1 좋아 → 2 the friend builds (three stages)
// → 3 cheer (voice) → the last block → 4 how do you feel (voice) → 5 why (two choices) → 6 the sticker, the end.

const art = (name) => import.meta.env.BASE_URL + 'art/tale/' + name + '.png'
// Castle stages: after yellow, blue, green; complete after the red one.
const BUILD = ['block_yellow', 'block_inprogress1', 'block_inprogress2']
const BUILD_STEP_MS = 1200
// Each stage picture has its own margins: where its yellow base is ([left, right] and bottom, fractions of the
// picture) and its height / width. The base is drawn the castle box's width, on the box's bottom (box 1 : 1.4).
const FIT = {
  block_yellow: [0.221, 0.775, 0.718, 1024 / 1536],
  block_inprogress1: [0.241, 0.759, 0.796, 1024 / 1536],
  block_inprogress2: [0.232, 0.762, 0.863, 1199 / 1312],
  block_completed: [0.227, 0.808, 0.979, 424 / 485],
}
const BOX = 1.4
function fit(name) {
  const [x0, x1, bottom, ratio] = FIT[name]
  const width = 1 / (x1 - x0)
  return { width: width * 100 + '%', left: -x0 * width * 100 + '%', bottom: (-(1 - bottom) * ratio * width * 100) / BOX + '%' }
}
// A stage of the castle: its picture (the finished one in three parts, so its two sparkle groups can swell once),
// and the red block when it comes along (rising, or already on top while the picture fades to the finished one).
const FADE_MS = 500
// The last block: shown in the friend's raised paw when its line is done (0.5 s), carried over in a low curve (2 s),
// held just above the top (0.4 s), set down (0.5 s).
const RED_MS = 3400
// Where the red block starts: on the raised paw (PaintedFriend face.paw, its top), as a shift of the block from its
// place on the castle (x: % of the block box's width, y: % of its height; the pair's layout in activities.css).
const PAW_FROM = { lion: ['-112.7%', '-15.4%'], rabbit: ['-114.6%', '-14.8%'], bear: ['-121%', '-29.5%'] }
function CastleStage({ name, mode, red, from }) {
  const parts = name === 'block_completed' ? ['joy-done-body', 'joy-spark joy-spark-l', 'joy-spark joy-spark-r'] : ['']
  return (
    <span className={'joy-stage' + (mode ? ' ' + mode : '')}>
      {parts.map((part) => <img key={part} className={part || undefined} src={art(name)} alt="" style={fit(name)} />)}
      {red && (
        <span className={'joy-castle-red' + (red === 'set' ? ' is-set' : '')}
          style={from ? { '--from-x': from[0], '--from-y': from[1] } : undefined}>
          <img src={art('block_red')} alt="" />
        </span>
      )}
    </span>
  )
}
const ASK_AGAIN = '다시 한 번 말해 줄래?'

// The child's name with its particles (받침): 아름 → 아름아 / 아름이…; 지우 → 지우야 / 지우…. No name: none.
export function childNameForms(name) {
  const n = (name || '').trim()
  if (!n) return null
  const code = n.charCodeAt(n.length - 1) - 0xac00
  const batchim = code >= 0 && code <= 11171 && code % 28 !== 0
  return { call: n + (batchim ? '아' : '야'), base: batchim ? n + '이' : n }
}

// 말풍선 줄바꿈: 줄을 바꿀 자리를 대사에 직접 '\n'으로 적는다(의미 단위, 1180×820에서 한 줄 약 15자 안).
// 말풍선은 문장마다 하나(bubbles), 그 안에서 '\n' 자리에서만 줄이 바뀐다 (ForestTale.jsx TaleScene).
// 목소리는 '\n'을 띄어쓰기처럼 읽는다.
export function joyLines(childName) {
  const c = childNameForms(childName)
  return {
    start: '나랑 같이\n블록 성을 만들어 볼래?',
    build: '내가 블록을\n하나씩 쌓아 볼게!',
    cheer: '마지막 블록을 쌓을 수 있게\n응원해 줄래?',
    cheered: '말해 줘서 고마워! 자, 조심조심 올려 볼게!',
    quiet: c ? `마음속으로 힘차게\n응원해 줬구나! 고마워, ${c.call}! 자, 조심조심 올려 볼게!`
      : '마음속으로 힘차게\n응원해 줬구나! 고마워! 자, 조심조심 올려 볼게!',
    done: c ? `드디어 우리 블록 성이\n완성됐어! 나는 ${c.base}랑 멋진 성을\n완성해서 정말 기뻐! 우리 ${c.base}는\n지금 기분이 어때?`
      : '드디어 우리 블록 성이\n완성됐어! 나는 너랑 멋진 성을\n완성해서 정말 기뻐! 너는 지금 기분이 어때?',
    happy: c ? `${c.base}도 기쁘구나!` : '너도 기쁘구나!',
    heard: '네 기분을 말해 줘서 고마워.',
    quietFeeling: '우리 함께 블록 성을 완성했어!',
    smile: c ? `환하게 웃는 걸 보니까\n${c.base}도 정말 기쁘구나!` : '환하게 웃는 걸 보니까\n너도 정말 기쁘구나!',
    why: '오늘 우리는\n무엇 때문에 기뻤을까?',
    right: c ? `정답이야~ ${c.base}랑 힘을 합쳐서\n멋진 블록 성을\n완성했기 때문이야!`
      : '정답이야~ 우리가 힘을 합쳐서\n멋진 블록 성을\n완성했기 때문이야!',
    wrong: '뒤에 완성된 블록 성을\n다시 볼까? 우리가 함께 성을\n멋지게 완성해서 기뻤지!',
    praise: c ? `${c.call}, 정말 잘했어! 마지막 스티커까지 모두 모았어!` : '정말 잘했어! 마지막 스티커까지 모두 모았어!',
  }
}
// Screen 6 (the usual end screen): the friend's line for this tale.
export const JOY_PRAISE = '정말 잘했어! 마지막 스티커까지 모두 모았어!'
const CHOICES = ['함께 블록 성을 완성해서', '블록 성이 무너져서']

const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches

// One or two sentences per bubble: a line is said sentence by sentence (a very short one, like '와!', stays with the
// next), each bubble 0.6 s after the voice of the one before.
export function bubbles(line) {
  const parts = line.split(/(?<=[.!?~])\s+/).filter(Boolean)
  const out = []
  for (const part of parts) {
    if (out.length && out[out.length - 1].length <= 3) out[out.length - 1] += ' ' + part
    else out.push(part)
  }
  return out
}
const BUBBLE_PAUSE_MS = 600

// onDone: the right answer's lines are over; screen 6 is the usual end screen (App Reward, with JOY_PRAISE).
export function JoyBlockTale({ friend, state, update, active, onDone, childName, walkId }) {
  const lines = joyLines(childName)
  const screen = state.joyScreen || 1
  const [read, setRead] = useState(null) // the line whose reading is done
  const [built, setBuilt] = useState(still() ? BUILD.length : 0) // screen 2: stages shown so far
  const [voice, setVoice] = useState({ listening: false, words: '' })
  const [said, setSaid] = useState('')
  const [response, setResponse] = useState(null)
  const [retryScreen, setRetryScreen] = useState(null)
  const [waiting, setWaiting] = useState(false)
  const conversation = useRef(null)
  const request = useRef(null)
  // Listening: on-device Korean recognition or the guardian's Azure choice (read each time, it can come later).
  const [voiceFailed, setVoiceFailed] = useState(false)
  const noVoice = voiceFailed || !voiceSupported()
  const [raising, setRaising] = useState(false)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])
  useLayoutEffect(() => {
    setWaiting(false)
    return () => {
      if (request.current) conversation.current = null
      request.current = null
    }
  }, [active, screen, walkId])

  // What the friend says now: the screen's line, or its answer to the child.
  const currentReply = response?.screen === screen ? response : null
  const askingAgain = retryScreen === screen
  const line = screen === 1 ? lines.start
    : screen === 2 ? lines.build
    : screen === 3 ? (state.joyCheer ? currentReply?.line || lines[state.joyCheer] : askingAgain ? ASK_AGAIN : lines.cheer)
    : screen === 4 ? (state.joyFeel ? currentReply?.line || lines[state.joyFeel] : askingAgain ? ASK_AGAIN : lines.done)
    : state.joyAnswer === 'right' ? lines.right : state.joyAnswer === 'wrong' ? lines.wrong : lines.why
  const lineRead = read === line
  // The bubble now: which sentence of this line (kept with the line, so a new line starts at its first).
  const parts = bubbles(line)
  const [partOf, setPartOf] = useState({ line: null, index: 0 })
  const part = partOf.line === line ? partOf.index : 0
  const bubble = parts[Math.min(part, parts.length - 1)]
  // 0.6 s between bubbles; after the last one the buttons come on at once. started: the line's voice began.
  const [started, setStarted] = useState(null)
  useNarration(bubble, () => {
    if (part + 1 < parts.length) setPartOf({ line, index: part + 1 })
    else if (!lineRead) lineDone()
  }, false, { hold: part + 1 < parts.length ? BUBBLE_PAUSE_MS : 0, liveVoice: voices.raon, onPlaybackStart: () => setStarted(line) })
  // Speaking (screens 3, 4): '말로 답하기' starts it, only '다 말했어요' ends it (never on quiet).
  const listenNow = active && lineRead && ((screen === 3 && !state.joyCheer) || (screen === 4 && !state.joyFeel))

  // Screen 2: the friend puts the blocks on one by one (at once when motion is reduced).
  useEffect(() => {
    if (screen !== 2 || built >= BUILD.length) return
    const step = setTimeout(() => setBuilt(built + 1), built === 0 ? 300 : BUILD_STEP_MS)
    return () => clearTimeout(step)
  }, [screen, built])
  useEffect(() => {
    if (screen !== 2 || built < BUILD.length || !lineRead) return
    // after the last hop and a short rest (2.4 s)
    const go = setTimeout(() => update({ joyScreen: 3 }), still() ? 0 : BUILD_STEP_MS * 2)
    return () => clearTimeout(go)
  }, [screen, built, lineRead]) // eslint-disable-line react-hooks/exhaustive-deps

  // '다 말했어요': judged now, from what was heard ('' for nothing).
  async function answer(text) {
    if (!active || request.current) return
    setSaid(text)
    setVoice({ listening: false, words: '' })
    if (text && walkId && api.enabled) {
      const pending = {}
      request.current = pending
      setWaiting(true)
      const saved = conversation.current
      const id = saved?.walkId === walkId && saved.screen === screen ? saved.id :
        (await api.startTalk(walkId, { character: animalKind(friend), castleStage: screen === 3 ? 'cheer' : 'feeling' }))?.conversationId
      if (request.current !== pending) return
      const result = id ? await api.sendTalkTurn(id, { text: text.slice(0, 200), inputMode: 'voice' }) : null
      if (request.current !== pending) return
      request.current = null
      setWaiting(false)
      if (result?.resolvedBy === 'llm' && result.reply && !result.fallbackToPicture) {
        setResponse({ screen, line: result.reply, expression: FACES.includes(result.expression) ? result.expression : 'neutral' })
        conversation.current = result.finished ? null : { id, walkId, screen: 4 }
      } else if (result?.offTopic && !askingAgain) {
        conversation.current = { id, walkId, screen }
        setRetryScreen(screen)
        return
      } else {
        conversation.current = null
      }
    }
    if (screen === 3) update({ joyCheer: text ? 'cheered' : 'quiet' })
    else if (screen === 4) update({ joyFeel: text ? 'heard' : 'quietFeeling' })
  }

  // After the friend's line: what comes next on this screen.
  function lineDone() {
    setRead(line)
    if (screen === 3 && state.joyCheer && !raising) {
      if (still()) return next4()
      setRaising(true)
      timer.current = setTimeout(() => { setRaising(false); next4() }, RED_MS)
    } else if (screen === 4 && state.joyFeel) {
      setSaid('')
      update({ joyScreen: 5, joyFeel: null })
    } else if (screen === 5 && state.joyAnswer === 'right') onDone()
  }
  function next4() {
    setSaid('')
    update({ joyScreen: 4, joyCheer: null })
  }

  const stage = screen === 1 ? null : screen === 2 ? BUILD[built - 1] : screen === 3 ? BUILD[2] : 'block_completed'
  // Each new stage fades in over the last one (0.5 s); the last one goes when it is done. Not when motion is reduced.
  const [layer, setLayer] = useState({ now: stage, was: null, fresh: false })
  if (layer.now !== stage) setLayer({ now: stage, was: still() ? null : layer.now, fresh: !still() })
  useEffect(() => {
    if (!layer.was) return
    const done = setTimeout(() => setLayer((l) => ({ ...l, was: null })), FADE_MS)
    return () => clearTimeout(done)
  }, [layer.was, layer.now])
  const looking = screen === 5 && state.joyAnswer === 'wrong'
  const words = voice.listening ? voice.words : said
  const talking = screen === 3 || screen === 4

  // The friend moves with the building (screen 2): a lean toward the castle and a small hop for each block,
  // the last one the same small hop (transform only, CSS; none when motion is reduced).
  const move = raising ? 'carry' : screen !== 2 || built === 0 ? undefined : built < BUILD.length ? (built % 2 ? 'hop-a' : 'hop-b') : 'hop-last'
  const mine = talking && (voice.listening || said)

  return (
    <section className="edu-board edu-spread joy-board" aria-label="블록 성 쌓기" data-joy-screen={screen}>
      {/* Where the other tales' card is (its buttons' height), without the card: what I said (the talk's own
        bubble), then this screen's buttons. The friend keeps clear of it as of the card (TaleScene). */}
      <div className="edu-paper joy-paper">
        {mine && (
          <p className="edu-talk-mine is-turn" aria-live={voice.listening ? 'polite' : undefined}>
            <span className="edu-talk-face" aria-hidden="true"><Icon name="child" size={30} /></span>
            <span className="edu-talk-words">
              {voice.listening && <span className="edu-talk-listening">듣고 있어요</span>}
              {words}
            </span>
          </p>
        )}
        <span className="joy-buttons">
          {screen === 1 && (
            <button type="button" className="edu-primary" disabled={!lineRead && started !== line} onClick={() => update({ joyScreen: 2 })}>좋아</button>
          )}
          {listenNow && (noVoice ? (
            <button type="button" className="edu-primary" onClick={() => answer('')}>다 말했어요</button>
          ) : (
            <span className="joy-voice" data-listening={voice.listening || undefined}>
              <StoryVoice key={screen} primary manualEnd choices={[]} active={active} waiting={waiting}
                onHeard={answer} onFail={() => setVoiceFailed(true)}
                onStatus={({ listening, words }) => setVoice({ listening, words })} />
            </span>
          ))}
          {screen === 5 && (
            <span className="edu-placement joy-choices" role="group" aria-label="기뻤던 까닭">
              {/* lesson 1's picture cards: the finished castle, the blocks fallen on the floor; each with its words */}
              {CHOICES.map((text, index) => (
                <button key={text} type="button"
                  className={answerClass('edu-picture-choice', {
                    right: index === 0 && state.joyAnswer === 'right', wrong: index === 1 && state.joyAnswer === 'wrong' })}
                  disabled={!lineRead || state.joyAnswer === 'right' || (index === 1 && state.joyAnswer === 'wrong')}
                  aria-pressed={index === 0 && state.joyAnswer === 'right'}
                  onClick={() => update({ joyAnswer: index === 0 ? 'right' : 'wrong' })}>
                  <span className="joy-card-picture" data-card={index === 0 ? 'done' : 'fallen'} aria-hidden="true">
                    {index === 0 ? <img src={art('block_completed')} alt="" />
                      : ['yellow', 'blue', 'green', 'red'].map((b) => <img key={b} data-block={b} src={art('block_' + b)} alt="" />)}
                  </span>
                  <span className="joy-card-words">{text}</span>
                </button>
              ))}
            </span>
          )}
        </span>
      </div>
      <TaleScene feeling="joy-block" page={screen - 1} active={active} speech={waiting ? talkThinking(friend?.name || '숲속 친구') : bubble} speechTurn="friend" speechLive
        speechNoTail={talkThinking(friend?.name || '숲속 친구')}>
        <span className="joy-raon" data-move={move}>
          {/* 화면 4 ('드디어 우리 블록 성이 완성됐어!', '…기쁘구나!'): 라온이가 웃는 눈 (PaintedFriend smileEyes). */}
          <Portrait friend={friend} feeling={currentReply?.expression || 'joy'} active={active}
            smileEyes={screen === 4 && !voice.listening && (!currentReply || currentReply.expression === 'joy')}
            gesture={voice.listening ? 'listen' : undefined} actionKey={'joy-' + screen + (voice.listening ? '-listen' : '')} />
        </span>
        <span className={'joy-castle' + (looking ? ' is-look' : '')} aria-hidden="true">
          {layer.was && (
            <CastleStage key={'was-' + layer.was} name={layer.was} mode="is-out"
              red={layer.was === BUILD[2] && stage === 'block_completed' ? 'set' : null} />
          )}
          {stage && <CastleStage key={stage} name={stage} mode={layer.fresh ? 'is-in' : ''} red={raising ? 'up' : null}
            from={PAW_FROM[animalKind(friend)]} />}
        </span>
        {/* 화면 5, 맞는 카드를 고른 뒤: 그 카드가 라온이와 성 오른쪽에 나란히 선다 (activities.css .joy-picked). */}
        {screen === 5 && state.joyAnswer === 'right' && (
          <span className="joy-picked" aria-hidden="true">
            <span className="edu-picture-choice is-selected">
              <span className="joy-card-picture" data-card="done"><img src={art('block_completed')} alt="" /></span>
              <span className="joy-card-words">{CHOICES[0]}</span>
            </span>
          </span>
        )}

      </TaleScene>
    </section>
  )
}
