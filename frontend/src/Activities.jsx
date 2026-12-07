import { Camera, ZoomIn } from 'lucide-react'
import { FriendLook } from './FriendLook.jsx'
import { journeyStops, raonLessonStickers } from './JourneyProgress.jsx'
import { useNarration, useSwapText } from './narration.js'
import { pagesOf, phrasesOf, sentencesOf } from './phrases.js'
import faceParts from '../../backend/app/content/face_parts.json' with { type: 'json' }
import { voices } from './voiceSsml.js'
import React, { Fragment, createContext, useContext, useEffect, useEffectEvent, useLayoutEffect, useRef, useState, useId } from 'react'
import { startFacePreview } from './facePreview.js'
import mirrorBaseline from './mirrorBaseline.json'
import { createMirrorSession, mirrorLine } from './mirrorSession.js'
import { feelingPractice, PracticeObject } from './FeelingPractice.jsx'
import { GuidePortrait, PaintedFriend } from './PaintedFriend.jsx'
import './activities.css'
import { TaleActions, TaleScene } from './ForestTale.jsx'
import { forestTales } from './forestTales.js'
import { surpriseContexts, taleClues, taleFeedbackOptions } from './learningFeedback.js'
import { emotions, tales } from './content.js'
import { StoryVoice, VOICE_LINES, voiceSupported } from './StoryVoice.jsx'
import { useMediaAccess } from './mediaAccess.js'
import { Icon } from './PanelIcon.jsx'
import { api } from './api.js'
import { childNameForms, JOY_PRAISE, JoyBlockTale } from './JoyBlockTale.jsx'
import { connectServerTalk, friendFace, heardLocally, localReply, namedTalk, nextEmote, quotedWords, saidLine, takeTurn, talkReply, usableTalk, waves } from './storyTalk.js'

// Emotion words and clues, from the shared emotions.json (one entry per emotion).
// LEGACY_TALK keeps the conversation that sessions saved before the picture books still use;
// a new emotion does not need one (its tale talk is used instead).
const LEGACY_TALK = {
  joy: {
    ask: '친구에게 어떤 말을 건네 볼까요?',
    choices: ['같이 놀자!', '불러 줘서 고마워.'],
    replies: ['좋아! 종이비행기를 함께 날려 보자.', '나도 고마워. 같이 노니까 즐거워.'],
    again: '비행기를 어디로 날려 볼까요?',
    extra: ['하늘로!', '나무 쪽으로!'],
    ends: ['하늘을 향해 비행기를 날렸어요.', '나무 쪽으로 비행기를 날렸어요.'],
  },
  sad: {
    ask: '친구에게 어떤 말을 건네 볼까요?',
    choices: ['옆에 있어 줄게.', '같이 다시 쌓을까?'],
    replies: ['내 옆에 있어 줘서 고마워.', '좋아. 함께 쌓으면 힘이 날 것 같아.'],
    again: '다음에는 무엇을 해 볼까요?',
    extra: ['잠깐 쉬자.', '블록을 모으자.'],
    ends: ['둘이 나란히 앉아 잠깐 쉬었어요.', '둘이 천천히 블록을 모았어요.'],
  },
  surprise: {
    ask: '친구에게 어떤 말을 건네 볼까요?',
    choices: ['나비가 있었구나!', '괜찮아?'],
    replies: ['응! 잎이 움직여서 깜짝 놀랐어.', '응, 괜찮아. 이제 천천히 보고 싶어.'],
    again: '나비를 어떻게 볼까요?',
    extra: ['여기서 보자.', '앉아서 보자.'],
    ends: ['둘은 서서 나비를 가만히 바라보았어요.', '둘은 나란히 앉아 나비를 보았어요.'],
  },
  anger: {
    ask: '차례를 지키도록 어떤 말을 해 볼까요?',
    choices: ['지금은 내 차례야.', '우리 차례로 타자.'],
    replies: ['맞아. 내가 먼저 기다렸다고 알려 줄래.', '좋아. 차례를 지키자고 말해 볼래.'],
    again: '또 도움이 필요하면 어떻게 할까요?',
    extra: ['선생님께 말해요.', '잠깐 쉬어요.'],
    ends: ['선생님께 차례를 지키고 싶다고 말했어요.', '벤치에 앉아 잠깐 쉬었어요.'],
  },
}
const FEELINGS = Object.fromEntries(
  Object.entries(emotions).map(([id, emotion]) => [id, { ...(LEGACY_TALK[id] || tales[id].talk), ...emotion }]),
)
const FIRST_TOPIC = Object.keys(FEELINGS)[0]
// Other names a topic may arrive with (label, English or similar Korean words) → emotion id.
const TOPIC_NAMES = Object.fromEntries(
  Object.entries(emotions).flatMap(([id, emotion]) => [emotion.label, ...(emotion.aliases || [])].map((name) => [name, id])),
)
function topicId(topic) {
  for (const key of [topic?.id, topic?.label, topic?.name, topic]) {
    if (typeof key === 'string' && (FEELINGS[key] || TOPIC_NAMES[key]))
      return TOPIC_NAMES[key] || key
  }
  return FIRST_TOPIC
}
export function animalKind(friend) {
  if (/rabbit|bunny|토끼/i.test(friend?.id + ' ' + friend?.species)) return 'rabbit'
  if (/bear|곰/i.test(friend?.id + ' ' + friend?.species)) return 'bear'
  return 'lion'
}
// 받침에 맞춘 '이/가': 라온이 → 라온이가, 곰곰 → 곰곰이
export function withSubject(name) {
  const code = name.charCodeAt(name.length - 1) - 0xac00
  return name + (code >= 0 && code < 11172 && code % 28 !== 0 ? '이' : '가')
}
function withFriend(name) {
  const code = name.charCodeAt(name.length - 1) - 0xac00
  return name + (code >= 0 && code < 11172 && code % 28 !== 0 ? '과' : '와')
}
export function Action({ children, ...props }) {
  return (
    <button type="button" className="edu-primary" {...props}>
      {children}
    </button>
  )
}
function Choice({ selected, bubble = false, children, ...props }) {
  return (
    <button
      type="button"
      className={'edu-choice' + (bubble ? ' edu-word-bubble' : '') + (selected ? ' is-selected' : '')}
      aria-pressed={Boolean(selected)}
      {...props}
    >
      {!bubble && <span className="edu-choice-mark" aria-hidden="true" />}
      {children}
    </button>
  )
}
export const CardPortrait = createContext('boy')

function EmotionCard({ feeling, alt = FEELINGS[feeling].clue, photo }) {
  const portrait = useContext(CardPortrait)
  const prefix = portrait === 'girl' ? 'girl-' : ''
  // Draft emotions (preview builds) have no card picture yet: show the clue in a card frame instead.
  const [missing, setMissing] = useState(false)
  if (missing) return <div className="edu-emotion-card edu-card-missing" role="img" aria-label={alt}>{alt}</div>
  return (
    <img
      onError={() => setMissing(true)}
      className="edu-emotion-card"
      src={import.meta.env.BASE_URL + 'art/cards/' + (photo || prefix + feeling + '.webp')}
      width="626"
      height="626"
      alt={alt}
      draggable={false}
    />
  )
}
export function Portrait({ friend, feeling, gesture, actionKey, active = true, emote = null, emoteKey, emoteNow = false, bow = false, smileEyes = false }) {
  const kind = animalKind(friend)
  const clue = feeling === 'neutral' ? '편안하게 기다리고 있어요.' : FEELINGS[feeling].clue
  return (
    <PaintedFriend
      charm={friend?.charm}
      headwear={friend?.headwear}
      kind={kind}
      src={friend?.image || import.meta.env.BASE_URL + 'art/' + kind + '.webp'}
      label={`${friend?.name || '숲속 친구'}의 얼굴. ${clue}`}
      {...{ feeling, gesture, actionKey, active, emote, emoteKey, emoteNow, bow, smileEyes }}
    />
  )
}
// '표정 크게 보기': the face up close in a card over a dark backdrop, 80% of the screen's short side. It closes
// with the big 닫기 button, a tap on the backdrop or Escape; the page behind cannot scroll or be touched.
function FaceZoom({ feeling, onClose, photo }) {
  const dialog = useRef(null)
  const [closing, setClosing] = useState(false)
  useLayoutEffect(() => {
    const element = dialog.current
    const trigger = document.activeElement
    const page = document.documentElement
    const old = [page.style.overflow, document.body.style.overflow]
    if (!element.open) element.showModal()
    page.style.overflow = document.body.style.overflow = 'hidden'
    return () => {
      if (element.open) element.close()
      ;[page.style.overflow, document.body.style.overflow] = old
      if (trigger?.isConnected) trigger.focus({ preventScroll: true })
    }
  }, [])
  function close() {
    if (closing) return
    // The card and backdrop fade out first (not with reduced motion).
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return onClose()
    setClosing(true)
    setTimeout(onClose, 160)
  }
  return (
    <dialog
      ref={dialog}
      className={'edu-face-zoom' + (closing ? ' is-closing' : '')}
      aria-label="표정 크게 보기"
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      onClick={(event) => {
        // A tap on the backdrop lands on the dialog itself, outside its box.
        if (event.target !== event.currentTarget) return
        const box = event.currentTarget.getBoundingClientRect()
        const inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom
        if (!inside) close()
      }}
    >
      {photo ? <EmotionCard feeling={feeling} photo={photo} /> : <FaceDetail feeling={feeling} />}
      <button type="button" className="edu-face-zoom-close" aria-label="닫기" onClick={close} autoFocus>
        <Icon name="close" size={22} />
      </button>
    </dialog>
  )
}
function FaceDetail({ feeling }) {
  return (
    <div className={'face-detail face-detail-' + feeling}>
      <div className="face-detail-image">
        <EmotionCard feeling={feeling} />
        <span aria-hidden="true" />
      </div>
    </div>
  )
}
// onVoiceDone: called once the line has been read (and its short hold), e.g. to read the next line.
export function Board({ title, description, illustration, guide, className = '', children, voiceLine = description || title, spokenLine, voiceHold, liveVoice, recordingUrl, focusKey = title, narrator = false, onVoiceDone }) {
  useNarration(voiceLine, onVoiceDone, narrator, { spoken: spokenLine, hold: voiceHold, liveVoice, recordingUrl })
  const heading = useRef(null)
  const id = useId()
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [focusKey])
  const prompt = (
    <div className="edu-header">
      <h1 id={id} tabIndex="-1" ref={heading}>
        {title}
      </h1>
      {description && <p>{description}</p>}
    </div>
  )
  const paper = (
    <div className="edu-paper">
      {prompt}
      {children && <div className="edu-task">{children}</div>}
    </div>
  )
  return (
    <section
      className={`edu-board ${illustration ? 'edu-spread' : 'edu-preparation'} ${className}`.trim()}
      aria-labelledby={id}
      data-narrator={narrator || undefined}
    >
      {illustration ? (
        <>
          {guide ? <div className="edu-board-guide">{guide}{paper}</div> : paper}
          {illustration}
        </>
      ) : (
        <>
          {prompt}
          {children}
        </>
      )}
    </section>
  )
}
// 라온이 목소리: 모든 화면이 같은 설정(voices.json raon: HyunsuNeural, 속도 +0%, 높이 +5%, 음량 100)으로 Azure 실시간.
const JOY_INTRO_VOICE = voices.raon
const JOY_IMAGERY = [
  null, null, 'face',
  'toys', 'snack', 'friends',
]
const JOY_IMAGE_LABELS = {
  toys: '장난감 기차를 가지고 노는 라온',
  snack: '맛있는 간식을 먹는 라온',
  friends: '보고 싶었던 친구들을 만나는 라온',
}

// 라온이 대사: 한 문장씩 (아주 짧은 문장, '안녕!'은 다음 문장과 함께). 문단(\n\n)도 문장 경계.
function Phrased({ text }) {
  return phrasesOf(text || '').map((line, index) => <Fragment key={index}>{index > 0 && <br />}{line}</Fragment>)
}

const EAT_SMILE_MS = 2600

// 그림 속 얼굴 살펴보기: 라온이가 부위를 말하면 그림의 그 부위에 둥근 테두리 + 바깥은 살짝 어둡게(스포트라이트).
// 대사 → 부위: 지금 읽는 문장에서 부위 낱말(입꼬리·입술·미소·입 → 입, 눈썹 → 눈썹, 눈 → 눈)을 찾아, 그 낱말이
// 나오는 때(문장 앞에서부터 글자 수 × SPOT_CHAR_MS, 목소리가 시작한 때부터)에 표시한다. 한 번에 하나, 다음 부위나
// 부위가 없는 문장이 오면 앞 표시가 사라진 뒤 바뀐다. 부위 자리: backend/app/content/face_parts.json (그림별 퍼센트).
const SPOT_WORDS = /(입꼬리|입술|미소|눈썹|입|눈)/g
const SPOT_PART = { 입꼬리: 'mouth', 입술: 'mouth', 미소: 'mouth', 입: 'mouth', 눈썹: 'brows', 눈: 'eyes' }
const SPOT_CHAR_MS = 150
function spotsIn(sentence) {
  const out = []
  for (const match of (sentence || '').matchAll(SPOT_WORDS)) {
    const part = SPOT_PART[match[1]]
    if (out[out.length - 1]?.part !== part) out.push({ part, at: match.index * SPOT_CHAR_MS })
  }
  return out
}
function FaceSpot({ feeling, part }) {
  const portrait = useContext(CardPortrait)
  const file = (portrait === 'girl' ? 'girl-' : '') + feeling + '.webp'
  const swap = useSwapText(part || '', 400)
  const place = faceParts[file]?.[swap.shown]
  if (!place) return null
  return (
    <span className="edu-face-spot" aria-hidden="true">
      <span key={swap.shown} className={'edu-face-spot-ring' + (swap.leaving ? ' is-leaving' : '')}
        style={{ '--x': place.x + '%', '--y': place.y + '%', '--w': place.w + '%', '--h': place.h + '%' }} />
    </span>
  )
}

function EmotionIntroduction({ feeling, friend, active, meaning, example, onNext, live = false, cakeDemo = false }) {
  const heading = useRef(null)
  const id = useId()
  const [latest, setLatest] = useState(null)
  const [scene, setScene] = useState(0)
  const [playingScene, setPlayingScene] = useState(null)
  // 케이크 먹기 (장면 3번째 대사의 목소리가 시작되면 한 번, activities.css .edu-joy-cake): 들어 올리기 → 한 입 →
  // 내려놓으며 오물오물(라온이가 아주 작게 위아래 3번) → EAT_SMILE_MS 뒤 웃으며 멈춤. 움직임 줄이기면 바로 마지막 모습.
  const cakeEating = cakeDemo && scene === 2 && playingScene === 2
  const cakeState = !cakeDemo || scene === 0 ? 'none' : cakeEating ? 'eating' : scene >= 3 ? 'bitten' : 'whole'
  const [cakeSmiled, setCakeSmiled] = useState(false)
  useEffect(() => {
    if (!cakeEating) return undefined
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const timer = setTimeout(() => setCakeSmiled(true), still ? 0 : EAT_SMILE_MS)
    return () => clearTimeout(timer)
  }, [cakeEating])
  const cakeSmile = cakeEating && cakeSmiled
  const [voiceCue, setVoiceCue] = useState(null) // 목소리가 시작된 문장 (scene * 100 + part)
  const [spot, setSpot] = useState(null) // 그림 속 얼굴에서 지금 표시하는 부위
  const liveJoy = live && feeling === 'joy'
  const fallbackLines = cakeDemo ? emotions.joy.cake_demo : emotions.joy.intro
  const imagery = liveJoy ? (cakeDemo ? null : JOY_IMAGERY[scene]) : 'face'
  useEffect(() => {
    if (!liveJoy) return
    let mounted = true
    api.joyIntro().then((intro) => {
      if (!mounted) return
      const lines = cakeDemo ? intro?.cakeDemo : intro?.lines
      setLatest(Array.isArray(lines) && lines.length === fallbackLines.length &&
        lines.every((line) => typeof line === 'string' && line.trim()) ? lines : fallbackLines)
    })
    return () => { mounted = false }
  }, [liveJoy, cakeDemo, fallbackLines])
  // 기쁨: 장면의 대사를 한 문장씩 읽고, 읽기 시작한 문장까지 카드에 보인다 (이미 나온 문장은 남는다).
  // 대사가 길면 장(page)으로 나눈다: 한 장에 줄(의미 단위)이 4줄까지. 음성이 끝나면 다음 장으로.
  const sentences = sentencesOf((latest || fallbackLines)[scene])
  // 케이크 장면의 마지막 대사('방금 내 얼굴 봤어? / 딸기 케이크를 먹고 입꼬리가 쏙 올라갔어. / 눈도 반달처럼
  // 웃었지! / 이번에는 …')는 한 장에 한 문장씩.
  const oneByOne = cakeDemo && scene === fallbackLines.length - 1
  const pageStarts = oneByOne ? sentences.map((_, index) => index) : pagesOf(sentences)
  const [said, setSaid] = useState({ scene: 0, part: 0 })
  const part = said.scene === scene ? Math.min(said.part, sentences.length - 1) : 0
  const lastPart = part >= sentences.length - 1
  const pageStart = pageStarts.filter((start) => start <= part).pop() ?? 0
  // 처음 장면: 글 상자 없이 감정 이름만 크게 (대사는 그대로 읽는다).
  const wordOnly = liveJoy && !cakeDemo && scene === 0
  // 기쁨 표정 사진 장면(그림 속 얼굴 살펴보기): 말풍선 없이 사진만 (대사는 그대로 읽는다).
  const photoOnly = liveJoy && !cakeDemo && imagery === 'face'
  const noCard = wordOnly || photoOnly
  // '방금 내 얼굴 봤어?'부터 '눈도 반달처럼 웃었지!'까지(첫 세 장) 말하는 동안 라온이가 한 번 더 웃는다.
  const raonSmile = cakeSmile || (oneByOne && part <= 2)
  // 대사 상자 글자: 장(또는 장면)이 바뀌면 상자는 그대로, 앞 글자가 0.25초 동안 사라진 뒤 새 글자가 나온다
  // (activities.css .edu-intro-card).
  const pageKey = scene + '-' + pageStart
  const pageLines = sentences.slice(pageStart, part + 1)
  const lastPage = useRef(null) // 상자에 마지막으로 보인 장 (감정 이름만 보이는 처음 장면은 없음)
  const [, setSwapped] = useState(0)
  const leaving = !noCard && lastPage.current !== null && lastPage.current.key !== pageKey
  useEffect(() => {
    if (noCard) {
      lastPage.current = null // 말풍선이 없던 장면 다음에는 지난 글을 지우는 단계 없이 바로
      return undefined
    }
    if (!leaving) {
      lastPage.current = { key: pageKey, lines: sentences.slice(pageStart, part + 1) }
      return undefined
    }
    const timer = setTimeout(() => {
      lastPage.current = { key: pageKey, lines: [] }
      setSwapped((count) => count + 1)
    }, 250)
    return () => clearTimeout(timer)
  }, [noCard, leaving, pageKey, part, latest]) // eslint-disable-line react-hooks/exhaustive-deps
  const card = leaving ? lastPage.current : { key: pageKey, lines: pageLines }
  function advanceJoy() {
    if (!lastPart) return setSaid({ scene, part: part + 1 })
    if (scene === fallbackLines.length - 1) onNext()
    else setScene(scene + 1)
  }
  useNarration(liveJoy ? (latest ? sentences[part] : undefined) : meaning + ' ' + example,
    liveJoy ? advanceJoy : onNext, false, liveJoy ? {
      liveVoice: JOY_INTRO_VOICE, hold: !lastPart ? 1200 : scene < 3 ? 1500 : 1200, cue: scene * 100 + part,
      onPlaybackStart: () => {
        if (cakeDemo) setPlayingScene(scene)
        setVoiceCue(scene * 100 + part)
      },
    } : undefined)
  // 얼굴 부위 표시: 문장이 바뀔 때, 그리고 그 문장의 목소리가 시작될 때(다시) 시간을 잰다.
  useEffect(() => {
    const marks = photoOnly ? spotsIn(sentences[part]) : []
    if (!marks.length) {
      setSpot(null)
      return undefined
    }
    const timers = marks.map((mark) => setTimeout(() => setSpot(mark.part), mark.at))
    return () => timers.forEach(clearTimeout)
  }, [photoOnly, scene, part, voiceCue, latest]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [feeling])

  return (
    <section className={`edu-board edu-intro${liveJoy ? ' edu-joy-intro' : ''}`} aria-labelledby={id}
      data-eating={cakeEating || undefined}>
      {imagery === 'face' && (
        <figure className="edu-figure">
          <EmotionCard feeling={feeling} />
          {photoOnly && <FaceSpot feeling={feeling} part={spot} />}
        </figure>
      )}
      {imagery && imagery !== 'face' && (
        <figure className={`edu-joy-thought edu-joy-thought--${imagery}`} role="img" aria-label={JOY_IMAGE_LABELS[imagery]} key={imagery}>
          <span style={{ backgroundImage: `url(${import.meta.env.BASE_URL}joy-intro-moments.png)` }} />
        </figure>
      )}
      <div className="edu-intro-guide">
        <GuidePortrait friend={friend} active={active} smileEyes={raonSmile} />
        {cakeDemo && (
          <div className="edu-joy-cake" data-visible={scene > 0} data-state={cakeState}>
            <img className="joy-cake-whole" src={`${import.meta.env.BASE_URL}joy-cake-whole.png`} alt="딸기 케이크"
              aria-hidden={cakeState !== 'whole' || undefined} />
            <img className="joy-cake-bitten" src={`${import.meta.env.BASE_URL}joy-cake-bitten.png`} alt="한 입 먹은 딸기 케이크"
              aria-hidden={cakeState === 'whole' || undefined} />
          </div>
        )}
        {wordOnly ? (
          <h1 className="edu-feeling-word" id={id} ref={heading} tabIndex="-1">{FEELINGS[feeling].label}</h1>
        ) : photoOnly ? (
          <h1 className="edu-intro-title" id={id} ref={heading} tabIndex="-1">{FEELINGS[feeling].label}</h1>
        ) : (
          <div className={'edu-paper edu-intro-card' + (leaving ? ' is-leaving' : '')}>
            {/* 이름표: 말하는 숲 친구(아이가 정한 이름, 기본 라온). 감정 이름은 읽기 도구용 제목. */}
            <span className="edu-intro-badge">{friend.name}</span>
            <h1 className="edu-intro-title" id={id} ref={heading} tabIndex="-1">{FEELINGS[feeling].label}</h1>
            {liveJoy
              ? card.lines.map((sentence, index) => (
                <p key={card.key + '-' + index}
                  className={'edu-line-in' + (index === 0 ? ' is-page-first' : '')}>
                  <span><Phrased text={sentence} /></span>
                </p>
              ))
              : <><p><Phrased text={meaning} /></p><p><Phrased text={example} /></p></>}
          </div>
        )}
      </div>
    </section>
  )
}

const PLACEMENT = [
  {
    target: 'joy',
    alternatives: ['joy', 'sad'],
    meaning: feelingPractice.joy.meaning,
    example: feelingPractice.joy.example,
    prompt: '기쁜 얼굴을 눌러 보아요.',
    hint: '웃으면서 입꼬리가 올라간 얼굴을 찾아봐요.',
  },
  {
    target: 'surprise',
    alternatives: ['anger', 'surprise'],
    meaning: '갑자기 무언가 나타나면 깜짝 놀라요.',
    example: '나비가 갑자기 날아와 눈이 동그래졌어요.',
    prompt: '놀란 얼굴을 눌러 보아요.',
    hint: '눈과 입이 동그래진 얼굴을 찾아봐요.',
  },
]
function QuizFeedback({ hint, illustration, friend, active, onContinue, nextLabel }) {
  const title = '딩동댕! 맞았어요!'
  return (
    <Board
      title={title}
      description={hint}
      voiceLine={title + ' ' + hint}
      illustration={illustration}
      guide={<GuidePortrait friend={friend} active={active} />}
    >
      <Action onClick={onContinue}>{nextLabel}</Action>
    </Board>
  )
}

function QuizHint({ level, detail, onNext }) {
  const hint = useRef(null)
  useEffect(() => {
    if (level) hint.current?.focus()
  }, [level])
  if (!level) return null
  return (
    <div className="edu-quiz-hint">
      <p ref={hint} tabIndex="-1" className="edu-note">{detail}</p>
      {level < 3 && <button type="button" className="edu-secondary" onClick={onNext}>
        {level === 1 ? '단서 하나 더 보기' : '친구와 함께 보기'}
      </button>}
    </div>
  )
}

export function LevelTest({ progress, onUpdate, onDone, friend, active }) {
  const state = progress.placement || {}
  const idx = state.index === 1 ? 1 : 0
  const item = PLACEMENT[idx]
  function update(values) {
    onUpdate({ placement: { ...state, index: idx, ...values } })
  }
  function advance() {
    // Each question's taps are kept so the result can be recorded (backend: POST /children/{id}/placement).
    const picks = [...(state.picks || []), item.target]
    const answers = [...(state.answers || []), { target: item.target, picks, usedHint: picks.length > 1 }]
    if (idx === 0) onUpdate({ placement: { index: 1, usedHint: Boolean(state.usedHint), answers } })
    else onDone(state.usedHint ? 'basic' : 'expand', answers)
  }
  if (state.choice === item.target) {
    return (
      <QuizFeedback
        hint={FEELINGS[item.target].clue}
        illustration={<figure className="edu-figure"><EmotionCard feeling={state.choice} /></figure>}
        friend={friend}
        active={active}
        onContinue={advance}
        nextLabel={idx === 0 ? '다음 얼굴 보기' : '준비 놀이 마치기'}
      />
    )
  }
  if (!state.introduced && !item.alternatives.includes(state.choice)) {
    return (
      <EmotionIntroduction
        feeling={item.target}
        friend={friend}
        active={active}
        meaning={item.meaning}
        example={item.example}
        onNext={() => update({ introduced: true })}
      />
    )
  }
  const hintLevel = state.hintLevel || (item.alternatives.includes(state.choice) ? 1 : 0)
  const hint = [null, item.example, item.hint, FEELINGS[item.target].clue][hintLevel]
  return (
    <Board title={item.prompt} voiceLine={hintLevel ? hint : item.prompt}>
      <div className="edu-placement-prompt">
        <div className="edu-placement">
          {item.alternatives.map((key) => (
            <button
              type="button"
              key={key}
              aria-label={FEELINGS[key].clue}
              className="edu-picture-choice"
              onClick={() => update({
                choice: key,
                usedHint: Boolean(state.usedHint) || key !== item.target,
                // wrong taps are kept for the placement record; the right one is added in advance()
                ...(key !== item.target ? {
                  picks: [...(state.picks || []), key],
                  hintLevel: Math.min(3, Math.max(state.hintLevel || 1, (state.picks?.length || 0) + 1)),
                } : {}),
              })}
            >
              <EmotionCard feeling={key} alt="" />
            </button>
          ))}
        </div>
        <QuizHint level={hintLevel} detail={hint} onNext={() => update({ hintLevel: hintLevel + 1 })} />
        <GuidePortrait friend={friend} className="edu-placement-guide" active={active} />
      </div>
    </Board>
  )
}

const JOY_QUIZ = [
  {
    intro: '사진 속 친구가 환하게 웃고 있어!',
    question: '활짝 웃을 때 어디가 올라갔나요?',
    options: ['입꼬리', '코'],
    correct: '맞았어! 기뻐서 활짝 웃을 때는 입꼬리가 위로 쏙 올라가!',
    retry: '친구의 입 모양을 다시 한번 볼까? 입꼬리가 위로 올라가 있지!',
    image: 'joy-quiz-1.png',
  },
  {
    intro: '이번에는 이 친구의 얼굴을 살펴볼까?',
    question: '어떤 감정일까요?',
    options: ['기쁨', '슬픔'],
    correct: '정답이야! 이 친구도 지금 ‘기쁨’을 느끼고 있어!',
    retry: '입꼬리가 올라가고 눈이 웃고 있지? 즐겁고 기분이 좋을 때 느끼는 감정을 골라 보자!',
    image: 'joy-quiz-2.png',
  },
]

// 맞히기 보기(감정 탐색 퀴즈, 동화 놀이 카드)의 공통 표시: 맞힌 보기는 .is-selected, 틀린 보기는 .is-wrong
// (0.4초 동안 흐려지고 회색, 다시 누를 수 없음: 쓰는 쪽에서 disabled도 함께). activities.css 참고.
export function answerClass(base, { right = false, wrong = false } = {}) {
  return base + (right ? ' is-selected' : '') + (wrong ? ' is-wrong' : '')
}

function JoyQuiz({ fact, friend, state, update, next, active, walkId, phase }) {
  const isFace = phase === 'discovery' || phase === 'cue-result'
  const quiz = JOY_QUIZ[isFace ? 0 : 1]
  const result = isFace ? state.cue === '입꼬리' : state.solved === true
  const retry = isFace ? Boolean(state.cue) && !result : state.solved === false
  const message = result ? quiz.correct : retry ? quiz.retry : quiz.intro
  const questionId = useId()
  const line = result || retry ? message : message + ' ' + quiz.question
  const spoken = result ? line.replace('!', '~!')
    : retry ? '음~, ' + line
      : isFace ? line : '자~, ' + line
  useNarration(line,
    result ? () => isFace ? update({ practicePhase: 'words', cue: null }) : next() : undefined,
    false, { liveVoice: JOY_INTRO_VOICE, hold: 1200, spoken })

  function pick(index) {
    const correct = index === 0
    if (isFace) {
      update({ cue: quiz.options[index], practicePhase: 'cue-result' })
      return
    }
    const selected = [correct ? fact.word : fact.opposite]
    if (walkId) api.answerEmotion(walkId, { selected, usedHint: Boolean(state.hinted) })
    update({ selected, solved: correct, practicePhase: 'word-result', hinted: Boolean(state.hinted) || !correct })
  }

  return (
    <section className="edu-board joy-quiz" aria-labelledby={questionId}>
      <figure className="joy-quiz-image">
        <img src={import.meta.env.BASE_URL + 'art/cards/' + quiz.image} alt="환하게 웃는 친구의 얼굴" />
      </figure>
      <div className="joy-quiz-card">
        <div className="joy-quiz-line">
          <GuidePortrait friend={friend} active={active} smileEyes={result} />
          <p aria-live="polite">{message}</p>
        </div>
        <div className="joy-quiz-question">
          <h1 id={questionId}>{quiz.question}</h1>
          <div className="joy-quiz-choices" role="group" aria-labelledby={questionId}>
            {quiz.options.map((label, index) => (
              <button key={label} type="button" disabled={result || (retry && index === 1)}
                className={answerClass('edu-choice', { right: result && index === 0, wrong: retry && index === 1 })}
                onClick={() => pick(index)}>
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}

function EmotionActivity({ fact, feeling, friend, state, update, next, expanded, active, walkId }) {
  const practice = feelingPractice[feeling]
  // Older walks saved word choices before the introductory scenes existed.
  const savedPhase = state.practicePhase || (state.selected || state.solved ? 'words' : 'intro')
  const wrongCue = savedPhase === 'cue-result' && state.cue !== practice.target
  const wrongWord = savedPhase === 'word-result' && state.solved !== true
  const phase = wrongCue ? 'discovery' : wrongWord ? 'words' : savedPhase
  const guide = <GuidePortrait friend={friend} active={active} />
  const card = <figure className="edu-figure"><EmotionCard feeling={feeling} /></figure>
  if (phase === 'intro' || phase === 'example') {
    return (
      <EmotionIntroduction
        feeling={feeling}
        friend={friend}
        active={active}
        meaning={practice.meaning}
        example={practice.example}
        live
        onNext={() => update({ practicePhase: 'experiment' })}
      />
    )
  }
  if (phase === 'experiment' || phase === 'reaction') {
    if (feeling === 'joy') {
      return (
        <EmotionIntroduction key="joy-cake-demo" feeling={feeling} friend={friend} active={active} live cakeDemo
          onNext={() => update({ practicePhase: 'discovery' })} />
      )
    }
    const revealed = phase === 'reaction'
    return (
      <Board
        title={revealed ? practice.afterTitle : practice.beforeTitle}
        description={revealed ? undefined : practice.before}
        voiceLine={revealed ? practice.reaction : practice.before}
        className={feeling === 'surprise' && !revealed ? 'edu-surprise-box' : undefined}
        illustration={
          <div className="edu-figure practice-field">
            <figure className="practice-field-friend">
              <Portrait friend={friend} feeling={revealed ? feeling : 'neutral'} active={active} gesture={revealed ? 'speak' : 'listen'} />
            </figure>
            <PracticeObject
              feeling={feeling}
              revealed={revealed}
              onAct={revealed ? undefined : () => update({ practicePhase: 'reaction' })}
            />
          </div>
        }
      >
        {revealed && (
          <>
            <blockquote className="edu-speech">{practice.reaction}</blockquote>
            <Action onClick={() => update({ practicePhase: 'discovery' })}>표정 살펴보기</Action>
          </>
        )}
      </Board>
    )
  }
  if (feeling === 'joy' && ['discovery', 'cue-result', 'words', 'word-result'].includes(phase)) {
    return <JoyQuiz fact={fact} friend={friend} state={state} update={update} next={next}
      active={active} walkId={walkId} phase={phase} />
  }
  if (phase === 'discovery') {
    const hintLevel = wrongCue ? state.cueHintLevel || 1 : 0
    const hint = [null, practice.example, practice.cueHint, practice.target + ' 모양을 그림에서 찾아봐요.'][hintLevel]
    return (
      <Board
        title={practice.cueQuestion}
        voiceLine={hintLevel ? hint : practice.cueQuestion}
        guide={guide}
        illustration={
          <div className="edu-figure practice-field practice-field-detail">
            <FaceDetail feeling={feeling} />
            {feeling !== 'joy' && <PracticeObject feeling={feeling} revealed />}
          </div>
        }
      >
        <QuizHint level={hintLevel} detail={hint} onNext={() => update({ cueHintLevel: hintLevel + 1 })} />
        <div className="practice-cue-options" role="group" aria-label="표정 단서">
          {practice.cues.map((cue) => (
            <Choice
              key={cue}
              onClick={() => update({ cue, practicePhase: 'cue-result', cueHintLevel: wrongCue ? Math.max(state.cueHintLevel || 1, 2) : 1 })}
            >
              {cue}
            </Choice>
          ))}
        </div>
      </Board>
    )
  }
  if (phase === 'cue-result' || phase === 'word-result') {
    const cueResult = phase === 'cue-result'
    return (
      <QuizFeedback
        hint={fact.clue}
        illustration={cueResult ? <figure className="edu-figure"><FaceDetail feeling={feeling} /></figure> : card}
        friend={friend}
        active={active}
        onContinue={() => {
          if (cueResult) update({ practicePhase: feeling === 'surprise' ? 'surprise-context' : 'words', cue: null })
          else next()
        }}
        nextLabel={cueResult ? '마음 낱말 고르기' : '감정 탐색 마치기'}
      />
    )
  }
  if (phase === 'surprise-context' || phase === 'fear-context') {
    const [title, line] = surpriseContexts[phase === 'surprise-context' ? 0 : 1]
    return (
      <Board title={title} description={line} illustration={card} guide={guide}>
        <Action onClick={() => update({ practicePhase: phase === 'surprise-context' ? 'fear-context' : 'words' })}>
          {phase === 'surprise-context' ? '또 다른 마음 살펴보기' : '마음 낱말 고르기'}
        </Action>
      </Board>
    )
  }
  const words = expanded ? [fact.word, fact.kin, fact.opposite] : [fact.word, fact.opposite]
  // Answer position per emotion (emotions.json 'oppositeFirst'), stable on repeat visits.
  if (fact.oppositeFirst) words.unshift(words.pop())
  const selected = !wrongWord && Array.isArray(state.selected)
    ? state.selected.filter((x) => words.includes(x))
    : []
  // The server only keeps a record (with whether a wrong answer was seen first); the screen judges answers.
  function record(choice) {
    if (walkId) api.answerEmotion(walkId, { selected: choice, usedHint: Boolean(state.hinted) })
  }
  function answer(correct, selection = selected) {
    record(selection)
    update({
      selected: selection, solved: correct, practicePhase: 'word-result',
      ...(correct ? {} : { hinted: true, wordHintLevel: state.hinted ? Math.max(state.wordHintLevel || 1, 2) : 1 }),
    })
  }
  function pick(word) {
    if (!expanded) return answer(word === fact.word, [word])
    update({
      practicePhase: 'words',
      selected: selected.includes(word) ? selected.filter((x) => x !== word) : [...selected, word],
    })
  }
  const hintLevel = state.hinted || wrongWord ? state.wordHintLevel || 1 : 0
  const hint = [null, practice.example, fact.clue, '이 마음은 ‘' + fact.label + '’이에요. 어울리는 말을 골라 봐요.'][hintLevel]
  return (
    <Board
      title="어떤 마음일까요?"
      className="edu-word-quiz"
      description={expanded ? '맞는 말을 하나나 두 개 골라요.' : '맞는 말 하나를 골라요.'}
      voiceLine={hintLevel ? hint : undefined}
      illustration={card}
      guide={guide}
    >
      <QuizHint level={hintLevel} detail={hint} onNext={() => update({ wordHintLevel: hintLevel + 1 })} />
      <div className={'edu-choices edu-word-options' + (expanded ? ' edu-multiple' : '')} role="group" aria-label="마음 낱말">
        {words.map((word) => (
          <Choice bubble={!expanded} key={word} selected={selected.includes(word)} onClick={() => pick(word)}>
            {word}
          </Choice>
        ))}
      </div>
      {expanded && (
        <div className="edu-word-confirm">
          <Action disabled={selected.length === 0} onClick={() => answer(selected.every((word) => word === fact.word || word === fact.kin))}>
            선택 확인하기
          </Action>
        </div>
      )}
    </Board>
  )
}
// onCamera(event, payload): 'on' (camera opened), 'failed' (request refused or failed), 'off' (stopped,
// rest, hidden tab, leaving), 'frame' ({ faces }, time). Frames stay on the device.
function useCamera(active, onCamera = () => {}) {
  const [status, setStatus] = useState('off')
  const [facePresent, setFacePresent] = useState(false)
  const [analysisRetrying, setAnalysisRetrying] = useState(false)
  const stopPreview = useRef(null)
  const stream = useRef(null),
    pending = useRef(0),
    video = useRef(null)
  const notify = useRef(onCamera)
  notify.current = onCamera
  function stop() {
    if (stream.current) notify.current('off')
    setAnalysisRetrying(false)
    pending.current += 1
    stopPreview.current?.()
    stopPreview.current = null
    stream.current?.getTracks().forEach((track) => track.stop())
    stream.current = null
    if (video.current) video.current.srcObject = null
  }
  function off() {
    stop()
    setFacePresent(false)
    setStatus('off')
  }
  useEffect(() => {
    if (!active) off()
    function hide() {
      if (document.hidden) off()
    }
    document.addEventListener('visibilitychange', hide)
    window.addEventListener('pagehide', off)
    return () => {
      document.removeEventListener('visibilitychange', hide)
      window.removeEventListener('pagehide', off)
      stop()
    }
  }, [active])
  async function start() {
    if (!active) return
    stop()
    const request = pending.current
    setFacePresent(false)
    setStatus('waiting')
    try {
      const acquired = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: 'user' },
      })
      if (request !== pending.current || document.hidden) {
        acquired.getTracks().forEach((track) => track.stop())
        return
      }
      stream.current = acquired
      acquired.getVideoTracks().forEach((track) =>
        track.addEventListener(
          'ended',
          () => {
            if (stream.current === acquired) off()
          },
          { once: true },
        ),
      )
      setStatus('on')
      notify.current('on', performance.now()) // the stream is granted: this counts as a camera practice
    } catch {
      if (request === pending.current) {
        setStatus('unavailable')
        notify.current('failed')
      }
    }
  }
  useEffect(() => {
    if (status === 'on' && video.current && stream.current) {
      const acquired = stream.current
      video.current.srcObject = acquired
      const element = video.current
      element
        .play()
        .then(() => {
          if (stream.current !== acquired) return
          try {
            stopPreview.current = startFacePreview(element, (present) => {
              if (stream.current !== acquired) return
              setFacePresent(present === true)
              setAnalysisRetrying(present === null)
              if (present === null) notify.current('frame', { faces: [], analysisUnavailable: true }, performance.now())
            }, (frame, time) => {
              if (stream.current === acquired) notify.current('frame', frame, time)
            })
          } catch {
            setFacePresent(false)
          }
        })
        .catch(() => {
          if (stream.current === acquired) {
            stop()
            setStatus('unavailable')
            notify.current('failed')
          }
        })
    }
  }, [status])
  return { status, video, start, off, facePresent, analysisRetrying }
}

function MirrorStars({ count }) {
  return (
    <p className="edu-mirror-stars" aria-hidden="true" data-stars={count}>
      {[1, 2, 3].map((star) => (
        <span key={star} className={star <= count ? 'is-filled' : undefined}>
          <img src={import.meta.env.BASE_URL + 'art/mirror-star.png'} alt="" />
        </span>
      ))}
    </p>
  )
}

function MirrorResult({ friend, stars, onContinue }) {
  const heading = useRef(null)
  useNarration('표정을 잘 따라 했어요! 마음을 전해 볼까요?')
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
  }, [])
  return (
    <section className="edu-board edu-mirror-result" aria-label="표정 연습 결과">
      <div className="edu-paper edu-mirror-result-card">
        <div className="edu-header">
          <h1 ref={heading} tabIndex="-1">표정을 잘 따라 했어요!</h1>
          <p>표정을 따라 하는 연습을 마쳤어요.</p>
        </div>
        <MirrorStars count={stars} />
      </div>
      <FriendLook className="edu-mirror-result-friend" friend={friend} alt={friend.name} />
      <div className="edu-paper edu-mirror-result-bubble">
        <button type="button" className="edu-primary edu-mirror-letter" onClick={onContinue}>
          <img className="edu-mirror-heart-art" src={import.meta.env.BASE_URL + 'art/raon-heart.png'} alt="" />
          <span className="edu-mirror-letter-label">마음 전하러 가기 <Icon name="next" size={18} /></span>
        </button>
      </div>
    </section>
  )
}

const JOY_MIRROR_LINES = [
  '사진 속에 있는 친구를 한번 볼까?',
  '입꼬리가 위로 올라가고, 눈도 반달처럼 살짝 웃고 있지?',
  '아름이도 사진 속 친구처럼 기쁜 표정을 직접 만들어 보자!',
]
function MirrorActivity({ fact, feeling, friend, active, state, update, next, walkId }) {
  // Score on the device (mirrorScore). Only the summary is recorded on the server.
  const mirror = useRef(null)
  if (!mirror.current || mirror.current.feeling !== feeling) {
    // ?mirrorScore=1: the team's webcam test with the provisional baseline (children do not see scores before
    // the baseline is confirmed: AGENTS.md).
    const force = typeof location !== 'undefined' && new URLSearchParams(location.search).get('mirrorScore') === '1'
    mirror.current = { feeling, session: createMirrorSession(mirrorBaseline, feeling, { force }) }
  }
  const [view, setView] = useState(null)
  const [resultStars, setResultStars] = useState(null)
  // Without camera permission (mediaAccess.js) the child copies the pictures; the camera is never offered.
  const allowed = useMediaAccess().camera
  const camera = useCamera(active && allowed && resultStars === null, (event, payload, time) => {
    const session = mirror.current.session
    if (event === 'on') session.cameraStarted(payload)
    else if (event === 'failed') session.cameraFailed()
    else if (event === 'off') {
      session.cameraStopped()
      setView(null)
    } else if (event === 'frame') {
      const next = session.frame(payload, time)
      if (next?.phase === 'locked') setResultStars(next.stars)
      // Re-render only when what the child sees changes (frames arrive about 10 times a second).
      setView((prev) => (prev && next && prev.phase === next.phase && prev.reason === next.reason
        && prev.stars === next.stars && prev.hint === next.hint ? prev : next))
    }
  })
  const scoreLine = camera.status === 'on' ? mirrorLine(view) : null
  // The prominent instruction and narration must agree with calibration. Otherwise the child may
  // already be smiling when that smile is stored as their resting face and subtracted from scores.
  const calibrating = mirror.current.session.supported && camera.status === 'on'
    && (!view || view.phase === 'calibrating')
  // While scoring, the instruction slot (front-end layout: the motion line) follows calibration, tracking
  // help, the expression hint, the hold and completion. Otherwise it shows the motion as before.
  const scoring = mirror.current.session.supported && camera.status === 'on'
  const practiceLine = !scoring ? fact.motion
    : camera.analysisRetrying ? '표정 분석을 다시 준비하고 있어요.'
    : calibrating ? '얼굴에 힘을 빼고 잠깐 기다려요.'
    : scoreLine ?? fact.motion
  // 말풍선 글이 바뀔 때: 앞 글 0.25초 사라짐 → 새 글 0.35초 나타남 (activities.css .edu-mirror-line)
  const practiceSwap = useSwapText(practiceLine)
  const joyPhoto = feeling === 'joy' ? 'joy-mirror.png' : undefined
  const practicing = Boolean(joyPhoto) || state.mirrorPhase === 'practice'
  const [joyGuideDone, setJoyGuideDone] = useState(false)
  const guidance = joyPhoto && !scoring
    ? (joyGuideDone ? '' : JOY_MIRROR_LINES.join(' '))
    : practiceLine
  const showPracticeLine = !joyPhoto || (scoring && !calibrating &&
    !['입꼬리를 위로 올려 봐요.', '그 표정으로 잠깐 있어 봐요.'].includes(practiceLine))
  const cameraOn = camera.status === 'on' || camera.status === 'waiting'
  const cameraLabel = {
    on: '카메라 끄기',
    waiting: '카메라 요청 취소',
    unavailable: '카메라 다시 켜기',
  }[camera.status] || '카메라로 내 모습 보기'
  const [zoomed, setZoomed] = useState(false)
  const ways = feelingPractice[feeling].expression
  const chosen = ways[state.mirrorChoice]
  const pastPractice = ['express', 'response', 'answer'].includes(state.mirrorPhase)
  const finishJoy = useEffectEvent(express)
  useEffect(() => {
    if (joyPhoto && active && (pastPractice || resultStars !== null)) finishJoy()
  }, [joyPhoto, active, pastPractice, resultStars])
  // 카메라 없이 할게요 (or no camera permission): copy the picture, then '따라 했어요' goes on. No stars.
  const copying = practicing && (Boolean(state.mirrorCopy) || !allowed)
  const waitGuide = Boolean(joyPhoto) && !joyGuideDone
  if (joyPhoto && pastPractice) return null
  if (state.mirrorPhase === 'express' || (chosen && ['response', 'answer'].includes(state.mirrorPhase))) {
    const showingAnswer = state.mirrorPhase === 'answer'
    const showingPractice = state.mirrorPhase === 'response'
    const title = showingAnswer ? '친구가 이렇게 답했어요' : '내 마음을 전해 봐요'
    const description = showingAnswer ? chosen.answer : showingPractice ? chosen.practice : '말이나 몸짓을 골라요.'
    return (
      <Board
        title={title}
        description={description}
        focusKey={state.mirrorPhase}
        guide={<GuidePortrait friend={friend} active={active} />}
        illustration={
          <figure className="edu-figure">
            <EmotionCard feeling={feeling} />
          </figure>
        }
      >
        {showingAnswer ? (
          <Action onClick={next}>연습 마치기</Action>
        ) : showingPractice ? (
          <Action onClick={() => update({ mirrorPhase: 'answer' })}>친구의 답 보기</Action>
        ) : (
          <div className="edu-choices" role="group" aria-label="마음을 전하는 방법">
            {ways.map((way, index) => (
              <button
                key={way.action}
                type="button"
                className="edu-reply"
                onClick={() => update({ mirrorPhase: 'response', mirrorChoice: index })}
              >
                {way.action}
              </button>
            ))}
          </div>
        )}
      </Board>
    )
  }
  function express() {
    camera.off()
    if (walkId) api.recordMirror(walkId, mirror.current.session.record())
    setResultStars(null)
    if (joyPhoto) next()
    else update({ mirrorPhase: 'express' })
  }

  if (resultStars !== null && !joyPhoto) return <MirrorResult friend={friend} stars={resultStars} onContinue={express} />
  return (
    <Board
      title={practicing ? '표정을 따라 해 봐요' : '친구의 표정을 살펴봐요'}
      className="edu-mirror-book"
      focusKey="mirror-practice"
      // Opening or closing the big picture does not stop or restart the friend's line.
      voiceLine={guidance}
      liveVoice={joyPhoto ? JOY_INTRO_VOICE : undefined}
      voiceHold={joyPhoto ? 0 : undefined}
      onVoiceDone={joyPhoto && !joyGuideDone ? () => setJoyGuideDone(true) : undefined}
      guide={<GuidePortrait friend={friend} active={active} />}
      illustration={
        <div className="edu-mirror-pages">
          <figure className="edu-figure edu-mirror-figure">
            <EmotionCard feeling={feeling} photo={joyPhoto} />
            <button type="button" className="edu-mirror-zoom" aria-label="표정 크게 보기" title="표정 크게 보기"
              onClick={() => setZoomed(true)}>
              <ZoomIn size={22} aria-hidden="true" />
            </button>
            {zoomed && <FaceZoom feeling={feeling} photo={joyPhoto} onClose={() => setZoomed(false)} />}
          </figure>
          {camera.status === 'on' && (
            <div className="edu-camera">
              <video ref={camera.video} muted autoPlay playsInline aria-label="이 기기의 내 모습" />
            </div>
          )}
        </div>
      }
    >
      {showPracticeLine && (
        <p className={'edu-response-copy edu-mirror-line' + (scoring ? ' edu-camera-status' : '') + (practiceSwap.leaving ? ' is-leaving' : '')}
          key={practiceSwap.shown} role={scoring ? 'status' : undefined}>{practiceSwap.shown}</p>
      )}
      {!scoring && (
        <p role="status" className="edu-note edu-camera-status">
          {camera.status === 'on'
            ? camera.facePresent
              ? '얼굴이 화면에 보여요.'
              : '내 모습은 이 화면에만 보여요.'
            : camera.status === 'waiting'
              ? '카메라를 열고 있어요.'
              : camera.status === 'unavailable'
                ? '카메라가 꺼져 있어요.'
                : null}
        </p>
      )}
      {scoring && view?.phase === 'scoring' && <MirrorStars count={view.stars} />}
      <div className="edu-mirror-actions">
        {practicing && !copying && (
          <button className="edu-secondary edu-mirror-camera-button" type="button"
            disabled={waitGuide} onClick={cameraOn ? camera.off : camera.start}>
            <Camera size={19} aria-hidden="true" /> {cameraLabel}
          </button>
        )}
        {practicing && !copying && (
          <button className="edu-secondary" type="button" disabled={waitGuide}
            onClick={() => {
              camera.off()
              update({ mirrorCopy: true })
            }}>
            카메라 없이 할게요
          </button>
        )}
        {copying && (
          <Action onClick={express} disabled={waitGuide}>따라 했어요</Action>
        )}
        {!practicing && (
          <Action onClick={() => update({ mirrorPhase: 'practice' })}>표정 연습 시작 <Icon name="next" size={18} /></Action>
        )}
        {practicing && !joyPhoto && !copying && (
          <button type="button" className="edu-mirror-next" onClick={express}>
            다음 활동 <Icon name="next" size={16} />
          </button>
        )}
      </div>
    </Board>
  )
}
// One note right under the choices holds both the voice guidance and the waiting line, on every device.
// The choices are disabled while the reply is on its way.
// The friend asks again, gently, when a spoken answer went off the story (or got no reply): then the choices.
export const TALK_REASK = '다시 물어볼게. 이 중에서 골라 줄래?'
// After the question is read, the child gets this long to start speaking before the choices come up (with the
// narration's own 2-second hold that makes about 5 seconds after the voice).
const TALK_HELP_DELAY = 3000
// While the friend's answer is on its way (the AI can take a few seconds), the friend thinks aloud in its bubble.
// 답을 기다리는 동안 친구 머리 위 말풍선: '라온이가 생각 중이에요'
export const talkThinking = (name) => withSubject(name) + ' 생각 중이에요'

// Lesson 3 talk, one screen for the whole conversation (question → my answer → friend's reply → next question →
// ending). One turn at a time: the friend's line is in the bubble over the friend (TaleScene), mine in the big
// bubble at the bottom of the card; past turns are not shown. Whose turn it is: the label by the dots and the
// highlighted bubble. Speaking comes first: '말로 답하기' alone, the choices after '도움', 5 seconds of silence, a
// failed or off-story answer, or at once where the device cannot listen.
function StoryTalk({ conversation, phase, said, friendName, turn, total, voice, showChoices, onHelp, onReply, onHeard,
  onVoiceStatus, waiting, active, note, finish, onStop, story, listening = false }) {
  const myTurn = phase === 'question' || phase === 'extra'
  const ending = phase === 'ending'
  const choices = phase === 'extra' ? conversation.extra : conversation.choices
  const turnLabel = ending ? null : myTurn ? '내 차례' : friendName + ' 차례'
  return (
    <div className="edu-talk" data-turn={ending ? 'end' : myTurn ? 'me' : 'friend'}>
      <div className="edu-talk-progress">
        <span className="edu-talk-dots" role="img" aria-label={`대화 ${total}번 중 ${turn + 1}번째`}>
          {Array.from({ length: total }, (_, index) => (
            <span key={index} className={index <= turn ? 'is-done' : undefined} />
          ))}
        </span>
        {turnLabel && <span className="edu-talk-turn" role="status">{turnLabel}</span>}
      </div>
      {myTurn && <p className="edu-prompt">{phase === 'extra' ? conversation.again : conversation.ask}</p>}
      {story && <p className="edu-story" role="status">{story}</p>}
      {myTurn && !listening && (showChoices ? (
        <div className="edu-choices edu-talk-choices" role="group" aria-label="친구에게 보낼 말">
          {choices.map((text, index) => (
            <button key={text} type="button" className="edu-reply" disabled={waiting} onClick={() => onReply(index)}>
              {text}
            </button>
          ))}
        </div>
      ) : (
        <button type="button" className="edu-secondary edu-talk-help" onClick={onHelp}>도움</button>
      ))}
      {/* While listening: '듣고 있어요' and the words heard so far, live. */}
      <p className={'edu-talk-mine' + (said || listening ? '' : ' is-empty') + (myTurn ? ' is-turn' : '')}
        aria-live={listening ? 'polite' : undefined}>
        <span className="edu-talk-face" aria-hidden="true"><Icon name="child" size={30} /></span>
        <span className="edu-talk-words">
          {listening && <span className="edu-talk-listening">듣고 있어요</span>}
          {said}
        </span>
      </p>
      {note && <p role="status" className="edu-note edu-talk-note">{note}</p>}
      <div className="edu-button-row edu-talk-actions">
        {ending ? finish : (
          <>
            {voice && (
              <StoryVoice key={phase} primary choices={choices} onReply={onReply} onHeard={onHeard} waiting={waiting || !myTurn}
                active={active} onStatus={onVoiceStatus} />
            )}
            <button type="button" className="edu-secondary" onClick={onStop}>그만할래요</button>
          </>
        )}
      </div>
    </div>
  )
}

function StoryActivity({ fact, feeling, friend, state, update, onComplete, active, walkId }) {
  const tale = forestTales[feeling]
  const pages = tale.pages
  // A walk saved on learning-feedback's separate friend-line screen ('consequence-line') opens the result.
  const savedPhase = state.phase === 'consequence-line' ? 'consequence' : state.phase
  const phase = [
    'situation',
    'act',
    'consequence',
    'question',
    'reply',
    'extra',
    'ending',
  ].includes(savedPhase)
    ? savedPhase
    : 'book'
  const savedPage = Number.isInteger(state.bookPage) ? state.bookPage : 0
  const page =
    phase === 'book' ? Math.max(0, Math.min(pages.length - 1, savedPage)) : pages.length - 1
  const reaction = phase === 'book' && page === pages.length - 1 && tale.finalPageReaction
  const showingReaction = Boolean(reaction && state.showBookReaction)
  const bookText = showingReaction ? reaction : pages[page]
  const sceneKey = phase + '-' + page + (showingReaction ? '-reaction' : '')
  const chosen = state.branch === 0 || state.branch === 1 ? state.branch : null
  const outcome = chosen == null ? null : tale.actions[chosen]
  const friendName = friend?.name || '숲속 친구'
  const inDialogue = ['question', 'reply', 'extra', 'ending'].includes(phase)
  const isConsequence = phase === 'consequence'
  // The result screen reads two lines: the narrator's (what happened), then the friend's. Back to the first
  // for each new result.
  const [lineDone, setLineDone] = useState(null)
  const lineTurn = phase === 'consequence' && lineDone === chosen
  useEffect(() => {
    if (phase !== 'consequence') setLineDone(null)
  }, [phase])
  // A conversation saved before the picture books existed keeps its original replies.
  // {친구} in the questions becomes the friend's name, as on the tale pages.
  const conversation = namedTalk(outcome ? tale.talk : fact, friend?.familiar || friendName)
  const isExtra = phase === 'extra'
  const isEnding = phase === 'ending'
  const practice = taleClues[feeling]
  const signal = practice?.signals[state.signal]
  const transfer = isEnding && practice && taleFeedbackOptions.transfer && state.transfer === true
  const transferFeedback = transfer ? practice.feedback[state.transferChoice] : null
  const lines = isEnding ? conversation.ends : conversation.replies
  const reply = talkReply(state, isEnding, lines)
  // Earlier sessions may have finished the exchange without selecting a line.
  const replyText = reply ? (isEnding ? reply : '“' + reply + '”') : '친구와 이야기를 나눴어요.'
  // What the friend says, shown in a speech bubble by the friend (no quotation marks): the chosen action's
  // result line, the friend's words quoted in the question ("속상했어."), and the friend's reply. The ending is narration and stays in the card. The quoted words only while the chosen action
  // left the friend with the tale's feeling (슬픔: 곁에서 쉴까? yes, 함께 다시 쌓을까? — already glad — no).
  const [waiting, setWaiting] = useState(false)
  const [listening, setListening] = useState(false)
  // A sentence the child said that got a reply. Memory only: never in session.js, so a reload drops it.
  const [spoken, setSpoken] = useState(null)
  // The talk (StoryTalk), all per turn (turnKey): talkHelp = '도움' opened the choices or the 5 seconds passed;
  // offTopic = a spoken answer got no reply, so the friend asks again with the choices; askRead = the question
  // has been read (the wait for speech starts); pendingSaid = my words while the reply is on its way.
  const myTurn = phase === 'question' || isExtra
  const turnKey = phase + '|' + chosen
  const [talkHelp, setTalkHelp] = useState(null)
  const [offTopic, setOffTopic] = useState(null)
  const [askRead, setAskRead] = useState(null)
  const [voiceNote, setVoiceNote] = useState('')
  const [liveWords, setLiveWords] = useState('')
  const [pendingSaid, setPendingSaid] = useState(null)
  // Without microphone permission (mediaAccess.js) or recognition on this device: the choices from the start.
  const voice = useMediaAccess().microphone && voiceSupported()
  const reAsking = myTurn && offTopic === turnKey
  const showChoices = !voice || talkHelp === turnKey || reAsking
  useEffect(() => {
    // Only while the child has said nothing yet this turn (never while listening or after speaking).
    const spokeThisTurn = pendingSaid?.key === turnKey || Boolean(liveWords)
    if (!myTurn || showChoices || listening || spokeThisTurn || waiting || askRead !== turnKey || !active) return
    const timer = window.setTimeout(() => setTalkHelp(turnKey), TALK_HELP_DELAY)
    return () => window.clearTimeout(timer)
  }, [myTurn, showChoices, listening, liveWords, pendingSaid, waiting, askRead, turnKey, active])
  // The friend's own words at the end (the AI's reply or the default line) go in the bubble in the friend's
  // voice; the tale's ending sentence is narration and stays in the card.
  // Only after a spoken answer (no tapped choice): a tapped choice's ending is the tale's narration, even from the server.
  const endByFriend = isEnding && Boolean(state.serverEnd) && !Number.isInteger(state.extraChoice)
  const thinking = waiting && myTurn && pendingSaid?.key === turnKey
  const friendSays = thinking ? talkThinking(friendName)
    : phase === 'consequence' && outcome ? outcome.line
    : reAsking ? TALK_REASK
    : phase === 'question' && outcome && outcome.expression === feeling ? quotedWords(conversation.ask)
    : phase === 'reply' && reply ? reply
    : endByFriend ? reply
    : null
  const latest = useRef(null)
  latest.current = { state, update, walkId, active }
  const mounted = useRef(true)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])
  const serverTalk = Boolean(walkId && outcome)
  const talkId = usableTalk(state, phase, serverTalk)
  const connection = useRef(null)
  const stillHere = (expectedPhase = phase) => mounted.current && latest.current.active
    && latest.current.walkId === walkId && latest.current.state.phase === expectedPhase
    && latest.current.state.branch === chosen
  function connectTalk() {
    if (talkId) return Promise.resolve(talkId)
    if (!serverTalk) return Promise.resolve(null)
    const key = `${walkId}|${chosen}|${phase}`
    if (connection.current?.key === key) return connection.current.promise
    const promise = connectServerTalk(api, walkId, {
      phase, choice: state.choice, inputMode: state.firstReplyMode || 'picture',
      character: friend?.id, actionIndex: chosen,
    }).then((id) => {
      if (!stillHere()) return null
      if (id) latest.current.update({ talkId: id })
      return id
    }).finally(() => {
      if (connection.current?.key === key) connection.current = null
    })
    connection.current = { key, promise }
    return promise
  }
  useEffect(() => {
    if (phase === 'question' && serverTalk && !talkId) connectTalk()
  }, [phase, serverTalk, talkId, walkId])
  function sendTurn(turn, id = talkId) {
    setWaiting(true)
    const isCurrent = () => stillHere() && (!latest.current.state.talkId || latest.current.state.talkId === id)
    return takeTurn(api, { talkId: id, phase, ...turn }, { isCurrent }).then((answer) => {
      setWaiting(false)
      if (answer?.patch) latest.current.update({ ...answer.patch,
        ...(!isExtra && Number.isInteger(turn.choice) ? { firstReplyMode: turn.inputMode || 'picture' } : {}) })
      return answer
    })
  }
  async function chooseReply(choice, inputMode = 'picture') {
    if (waiting) return
    setPendingSaid({ key: turnKey, text: (isExtra ? conversation.extra : conversation.choices)?.[choice] })
    setWaiting(true)
    // Wait for an in-flight first connection rather than silently abandoning server talk on a fast tap.
    const id = talkId || (phase === 'question' ? await connectTalk() : null)
    if (!stillHere()) { setWaiting(false); return }
    if (!id) {
      setWaiting(false)
      return update({ ...localReply(choice, isExtra), ...(!isExtra ? { firstReplyMode: inputMode } : {}) })
    }
    await sendTurn({ choice, inputMode }, id)
  }
  // A spoken answer always gets the friend's reply and the talk goes on: the AI's reply when the server has one;
  // when the AI says the words are off the story, the friend asks again once (reAsking) and the next answer is
  // taken whatever it is; otherwise (no server, no key, a failed call) the closest choice's line or the tale's
  // default line (storyTalk.heardLocally). Resolves true: the child is never sent to the choices for speaking.
  async function sayReply(text) {
    if (waiting) return true
    setPendingSaid({ key: turnKey, text })
    setWaiting(true)
    const next = isExtra ? 'ending' : 'reply'
    const firstMode = !isExtra ? { firstReplyMode: 'voice' } : {}
    // This also restores a missing conversation at the second question using the actual first choice.
    const id = talkId || await connectTalk()
    if (!stillHere()) { setWaiting(false); return true }
    let keep = {}
    if (id) {
      const isCurrent = () => stillHere() && (!latest.current.state.talkId || latest.current.state.talkId === id)
      const answer = await takeTurn(api, { talkId: id, phase, text, inputMode: 'voice' }, { isCurrent })
      if (!answer) { setWaiting(false); return true } // the scene moved on
      if (answer.answered) {
        setWaiting(false)
        setSpoken({ phase: next, text })
        latest.current.update({ ...answer.patch, ...firstMode })
        return true
      }
      if (answer.offTopic && offTopic !== turnKey) {
        setWaiting(false)
        if (answer.patch) latest.current.update(answer.patch)
        setOffTopic(turnKey)
        return true
      }
      keep = answer.patch || {}
    }
    setWaiting(false)
    setSpoken({ phase: next, text })
    latest.current.update({ ...keep, ...heardLocally(conversation, text, isExtra), ...firstMode })
    return true
  }
  const said = myTurn ? (pendingSaid?.key === turnKey ? pendingSaid.text : null) : saidLine(state, phase, conversation, spoken)
  let title = tale.title
  if (phase === 'situation') title = tale.situation
  if (phase === 'act') title = '이때 어떻게 할까요?'
  if (isConsequence && outcome) title = outcome.title
  if (inDialogue) title = isEnding ? '이야기를 마쳤어요' : withFriend(friendName) + ' 나누는 이야기'
  if (transfer) title = transferFeedback ? '친구에게 이렇게 다가갔어요' : '다른 상황에서는 어떻게 할까요?'
  const showActions = phase === 'act' || (isConsequence && !outcome)
  const afterChoice = (isConsequence || inDialogue) && outcome != null
  let expression = feeling
  if (phase === 'book' && (page < pages.length - 1 || (reaction && !showingReaction))) expression = 'neutral'
  if (afterChoice) expression = outcome.expression
  // The paw stays still (listen or nod) but when greeting: the first page and a waving ending (storyTalk.waves).
  let gesture = phase === 'act' ? 'listen' : 'nod'
  // Talk scenes: listen while the child chooses or speaks, then each line's face with nod.
  const face = inDialogue && outcome ? friendFace(state, phase, conversation, outcome.expression) : null
  if (face) ({ expression, gesture } = face)
  if (waves(feeling, phase, page, state.extraChoice)) gesture = 'speak'
  if (listening) gesture = 'listen'
  // Thinking about the child's words: a calm face, listening.
  if (thinking) ({ expression, gesture } = { expression: 'neutral', gesture: 'listen' })
  // One whole-body movement for the new face at page 3 / the scene, a result, the friend's reply or the
  // ending (storyTalk.nextEmote).
  const [emote, setEmote] = useState(null)
  useLayoutEffect(() => {
    setEmote((previous) => nextEmote(previous, phase, expression, phase === 'book' ? page : null))
  }, [phase, expression, page])
  const finish = (
    <Action onClick={() => {
      if (phase === 'reply' && talkId) api.endTalk(talkId)
      onComplete()
    }}>동화 놀이 마치기</Action>
  )
  return (
    <Board
      title={title}
      className={isConsequence || inDialogue ? 'edu-tale-dialogue' : undefined}
      // The result: the narrator reads what happened, then the friend's line in the bubble follows.
      narrator={phase === 'book' || (phase === 'consequence' && Boolean(outcome) && !lineTurn) || (isEnding && !endByFriend)}
      // The talk: a question read → the wait for speech starts; the friend's reply read → 1 second, then the next
      // question on the same screen.
      onVoiceDone={phase === 'consequence' && outcome && !lineTurn ? () => setLineDone(chosen)
        : myTurn && !reAsking ? () => setAskRead(turnKey)
        : phase === 'reply' && !transfer ? () => update({ phase: 'extra' })
        : undefined}
      voiceHold={phase === 'reply' ? 1000 : undefined}
      voiceLine={transfer ? transferFeedback || practice.scene
        : phase === 'book' ? bookText.replaceAll('{친구}', '숲 친구')
        : phase === 'situation' ? signal || tale.explanation
        : isConsequence && outcome ? (lineTurn ? outcome.line : outcome.event)
        : reAsking ? TALK_REASK
        : phase === 'question' ? conversation.ask
        : isExtra ? conversation.again
        : phase === 'reply' || isEnding ? replyText : title}
      // Recordings were made with '숲 친구'; without one the machine voice reads the page as shown.
      spokenLine={!transfer && phase === 'book' ? bookText.replaceAll('{친구}', friend?.familiar || friendName) : undefined}
      focusKey={transfer ? title : sceneKey}
      illustration={
        <TaleScene
          feeling={feeling}
          page={page}
          branch={isConsequence || inDialogue ? chosen : null}
          ending={isEnding && outcome ? state.extraChoice : null}
          active={active}
          speech={transfer ? null : friendSays}
          speechTurn={!inDialogue || reAsking ? undefined : thinking || phase === 'reply' || endByFriend ? 'friend' : 'me'}
          speechLive={!transfer && (phase === 'reply' || thinking)}
          speechNoTail={talkThinking(friendName)}
        >
          <Portrait
            friend={friend}
            feeling={expression}
            active={active}
            gesture={gesture}
            actionKey={sceneKey + (listening ? '-listen' : '')}
            emote={emote?.feeling}
            emoteKey={emote?.key}
            emoteNow={emote?.phase === phase}
            bow
          />
        </TaleScene>
      }
    >
      {phase === 'book' && (
        <>
          <p className="edu-story">
            {bookText.replaceAll('{친구}', friend?.familiar || friendName)}
          </p>
          {page + 1 < pages.length ? (
            <Action onClick={() => update({ phase: 'book', bookPage: page + 1 })}>다음 장</Action>
          ) : reaction && !showingReaction ? (
            <Action onClick={() => update({ showBookReaction: true })}>다음 문장</Action>
          ) : (
            <Action onClick={() => update({ phase: 'situation' })}>장면 살펴보기</Action>
          )}
        </>
      )}
      {phase === 'situation' && (
        <>
          <p className="edu-story" aria-live="polite">{signal || tale.explanation}</p>
          {practice && (
            <div className="edu-signal-choices" role="group" aria-label="친구의 단서 살펴보기">
              {['표정', '몸짓', '말과 목소리'].map((label, index) => (
                <button key={label} type="button" className="edu-secondary" aria-pressed={state.signal === index}
                  onClick={() => update({ signal: index })}>{label}</button>
              ))}
            </div>
          )}
          <Action onClick={() => update({ phase: 'act' })}>내가 해 보기</Action>
        </>
      )}
      {showActions && (
        <TaleActions
          actions={tale.actions}
          onChoose={(branch) => {
            if (walkId) api.pickStoryAction(walkId, branch)
            // A new action starts a new talk about its result (an earlier talk was about the other action).
            update({ phase: 'consequence', branch, talkId: null })
          }}
        />
      )}
      {phase === 'consequence' && outcome && (
        <>
          <p className="edu-story">{outcome.event}</p>
          {practice && taleFeedbackOptions.observeHint && <p className="edu-note">{practice.observe[chosen]}</p>}
          <div className="edu-button-row">
            <Action onClick={() => update({ phase: 'question' })}>친구와 대화하기</Action>
            <button type="button" className="edu-secondary" onClick={() => update({ phase: 'act' })}>
              다른 방법 해 보기
            </button>
          </div>
        </>
      )}
      {transfer && (
        <>
          <p className="edu-story">{transferFeedback || practice.scene}</p>
          {transferFeedback ? (
            <Action onClick={() => update({ transfer: false, transferChoice: null })}>이야기로 돌아가기</Action>
          ) : (
            <div className="edu-choices" role="group" aria-label="친구에게 다가가는 방법">
              {practice.choices.map((choice, index) => (
                <Choice key={choice} onClick={() => update({ transferChoice: index })}>{choice}</Choice>
              ))}
            </div>
          )}
        </>
      )}
      {!transfer && inDialogue && (
        <StoryTalk
          conversation={conversation}
          phase={phase}
          said={myTurn && listening ? liveWords : said}
          friendName={friendName}
          turn={phase === 'question' || phase === 'reply' ? 0 : 1}
          total={conversation.extra?.length ? 2 : 1}
          voice={voice}
          showChoices={showChoices}
          onHelp={() => setTalkHelp(turnKey)}
          onReply={chooseReply}
          onHeard={sayReply}
          listening={listening}
          onVoiceStatus={({ listening: on, message, words }) => {
            setListening(on)
            setLiveWords(words || '')
            // Nothing was heard (or the microphone failed): the choices, as when 5 seconds pass.
            if (message === VOICE_LINES.useChoices || message === VOICE_LINES.heardUseChoices) setTalkHelp(turnKey)
            setVoiceNote(on ? '' : message)
          }}
          waiting={waiting}
          active={active}
          note={waiting ? (thinking ? '' : '생각하고 있어요.') : myTurn ? voiceNote : ''}
          story={isEnding && !endByFriend ? replyText : null}
          onStop={() => {
            if (talkId) api.endTalk(talkId)
            onComplete()
          }}
          finish={practice && taleFeedbackOptions.transfer ? (
            // learning-feedback: 다른 상황에서도 해 보기 next to the main button (off: taleFeedbackOptions).
            <>
              {finish}
              <button type="button" className="edu-secondary" onClick={() => update({ transfer: true, transferChoice: null })}>
                다른 상황에서도 해 보기
              </button>
            </>
          ) : finish}
        />
      )}
    </Board>
  )
}
export function LessonStickerCalendar({ day, friend, step }) {
  const [, month, date] = day.split('-').map(Number)
  return (
    <section className="edu-sticker-calendar" aria-label="산책 스티커 달력">
      <header><time dateTime={day}>{month}월 {date}일</time></header>
      <ol aria-label="학습 스티커">
        {journeyStops.map((name, index) => {
          const earned = index <= step
          return (
            <li key={name}>
              <span className="edu-calendar-slot" data-earned={earned}>
                {earned && (
                  <span className={'edu-calendar-sticker' + (index === step ? ' is-landing' : '')}>
                    {friend.id === 'lion' ? (
                      <img className="edu-calendar-illustration" src={import.meta.env.BASE_URL + 'art/' + raonLessonStickers[index]} alt={friend.name + ' 스티커'} />
                    ) : (
                      <FriendLook friend={friend} alt={friend.name + ' 스티커'} />
                    )}
                  </span>
                )}
              </span>
              <span>{name}</span>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
const LESSON_DONE = ['감정 탐색을 마쳤어요', '표정 거울을 마쳤어요', '동화 놀이를 마쳤어요']
// 학습을 마친 화면 (학습 1·2·3 같은 모양: 날짜와 3칸 스티커 달력, 버튼 하나). 라온이가 차례로 읽는다.
// 기쁨은 다른 기쁨 화면과 같은 최신 목소리(Azure, JOY_INTRO_VOICE)로 읽고, Azure가 없을 때만 녹음(raon-audio.js).
// 감정 탐색 끝: 제목만. 기쁨 동화 끝: 칭찬(음성만, 글은 없음) → '동화 놀이를 마쳤어요. 스티커를 보러 갈까요?'.
function LessonComplete({ step, feeling, friend, active, day, label, onNext, stickers, childName }) {
  const title = LESSON_DONE[step]
  const joy = feeling === 'joy'
  const joyMirror = step === 1 && joy
  const praise = step === 1 ? '편한 방법으로 표정을 연습하고 마음을 전했어요!'
    : step === 2 ? (joy ? JOY_PRAISE : '친구의 반응을 살펴보고 이야기를 나눴어요!') : null
  const shownPraise = step === 0 || joyMirror || (step === 2 && joy) ? undefined : praise
  // 기쁨 감정 탐색·표정 거울 끝: 라온이가 아이 이름을 불러 칭찬한다 (이름이 없으면 '아름').
  const child = joy && step < 2 ? childNameForms(childName) || childNameForms('아름') : null
  const lines = child
    ? [step === 0
      ? `${child.call} 정말 잘했어! 이제 ${child.base}도 나처럼 기쁜 표정을 직접 만들어 볼까?`
      : `${child.base} 두 번째 스티커까지 모았네! 기쁜 표정이 정말 멋졌어! 이제 동화 속으로 들어가서 내가 기뻐하는 이야기도 함께 볼까?`]
    : step === 0 ? [title]
      : stickers ? [praise, title + '. 스티커를 보러 갈까요?']
        : [title, praise]
  const [said, setSaid] = useState(0)
  const last = said >= lines.length - 1
  return (
    <Board title={title} description={shownPraise} voiceLine={lines[Math.min(said, lines.length - 1)]}
      voiceHold={last ? undefined : 300} onVoiceDone={last ? undefined : () => setSaid(said + 1)}
      liveVoice={joy ? JOY_INTRO_VOICE : undefined}
      className="edu-lesson-complete" illustration={<figure className="edu-figure"><Portrait friend={friend} feeling="joy" active={active} /></figure>}>
      <LessonStickerCalendar day={day} friend={friend} step={step} />
      {/* 놀이 골라서 다시 하기: one play only, then back to where it was chosen. */}
      <Action onClick={onNext}>{label}</Action>
    </Board>
  )
}
export function Lesson({ progress, onUpdate, onComplete, onReplayDone, onEndTale, friend, topic, active = true }) {
  const feeling = topicId(topic),
    fact = FEELINGS[feeling],
    step = Number(progress.step) || 0
  const saved = progress.activity
  const state = saved?.step === step && saved?.topic === feeling ? saved : { step, topic: feeling }
  function update(values) {
    onUpdate({ activity: { ...state, ...values } })
  }
  function next() {
    update({ completed: true })
  }
  if (state.completed) {
    // 동화 놀이 끝 (오늘의 산책): 도장판 보기 하나 → 산책을 마치고 도장판에서 새 도장을 찍는다.
    const toStickers = step === 2 && !progress.replay && !progress.reviewTopicId
    return (
      <LessonComplete key={step} step={step} feeling={feeling} friend={friend} active={active} day={progress.day}
        childName={progress.childName}
        label={progress.replay ? '놀이 마치기' : toStickers ? '도장판 보기' : step === 2 ? '산책 마치기' : '다음으로'}
        onNext={progress.replay ? onReplayDone : toStickers ? () => onEndTale('stickers')
          : step === 2 ? onComplete : () => onUpdate({ step: step + 1, activity: null })}
        stickers={toStickers} />
    )
  }
  if (step === 0)
    return (
      <EmotionActivity
        fact={fact}
        feeling={feeling}
        friend={friend}
        state={state}
        update={update}
        expanded={progress.level === 'expand'}
        active={active}
        next={next}
        walkId={progress.walkId}
      />
    )
  if (step === 1)
    return (
      <MirrorActivity
        fact={fact}
        feeling={feeling}
        friend={friend}
        active={active}
        state={state}
        update={update}
        next={next}
        walkId={progress.walkId}
      />
    )
  // 기쁨: the block castle tale (JoyBlockTale.jsx) instead of the tale.
  if (feeling === 'joy')
    return (
      <JoyBlockTale friend={friend} state={state} update={update} active={active} childName={progress.childName} walkId={progress.walkId}
        onDone={progress.replay ? () => onEndTale('welcome') : next} />
    )
  return (
    <StoryActivity
      fact={fact}
      feeling={feeling}
      friend={friend}
      state={state}
      update={update}
      onComplete={progress.replay ? onReplayDone : progress.reviewTopicId ? next : onComplete}
      active={active}
      walkId={progress.walkId}
    />
  )
}
