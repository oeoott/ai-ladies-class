import { useNarration } from './narration.js'
import { GuidePortrait } from './PaintedFriend.jsx'
import { FriendLook } from './FriendLook.jsx'
import { GuardianGate } from './GuardianGate.jsx'
import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { PawPrint, Play, Sprout } from 'lucide-react'
import { LearningAdventure } from './LearningAdventure.jsx'
import { Icon, MenuTile } from './PanelIcon.jsx'
import {
  GuardianAccountInfo, GuardianConsent, GuardianDashboard, GuardianDeleteAccount, GuardianResetPassword, GuardianSignIn, GuardianVerifyEmail,
  PeriodToggle,
} from './GuardianAccount.jsx'
import { periodFor, weekWalks } from './dashboard.js'
import { api } from './api.js'
import { GuardianConsentHistory, GuardianPrivacy, GuardianWithdraw } from './GuardianPrivacy.jsx'
import { mediaSummary } from './mediaAccess.js'
import { topics } from './session.js'
import './panels.css'

// 첫 방문 회원가입 단계 수: 계정 만들기, 아이 이름, 개인정보 동의, 보호자 비밀번호
const SIGNUP_STEPS = 4

// The report panel lists the latest walks only.
const REPORT_WALKS = 5
const LEVELS = { basic: '기본 과제', expand: '확장 과제' }
const NOTHING_YET = '아직 없어요'
const counted = (n, text) => (n ? text : NOTHING_YET)

// Guardian settings: groups with a heading and a two-column tile grid; every tile has one small line under its
// name ('아직 없어요' when there is nothing yet). Without a server address the dashboard and account tiles are
// left out (and the account group with them).
// This week's walks for the 학습 대시보드 tile: signed in, the server's count (the dashboard's own number);
// signed out, the days with a sticker on this device. null while the server's count is coming (or failed).
function useWeekWalks(guardian, records) {
  const signedIn = Boolean(guardian.token && guardian.profileId)
  const [server, setServer] = useState(null)
  useEffect(() => {
    if (!signedIn) return undefined
    let alive = true
    api.report(guardian.token, guardian.profileId, periodFor('week')).then((result) => {
      if (alive) setServer(result.data?.walks?.completed ?? null)
    })
    return () => { alive = false }
  }, [signedIn, guardian.token, guardian.profileId])
  return signedIn ? server : weekWalks(records)
}

function Guardian({ onOpen, onSignOut, guardian, accountEnabled, records, level, friend, media, speech }) {
  // 로그아웃 at the bottom, apart from the tiles, once signed in; asks once before it signs out.
  const [leaving, setLeaving] = useState(false)
  const week = useWeekWalks(accountEnabled ? guardian : {}, records)
  const recent = Math.min(records.length, REPORT_WALKS)
  const groups = [
    ['학습 및 설정', [
      accountEnabled && { icon: 'chart', name: '학습 대시보드', open: 'dashboard', detail: week === null ? null : counted(week, `이번 주 ${week}번`) },
      { icon: 'letter', name: '학습 리포트', open: 'report', detail: counted(recent, `최근 ${recent}회`) },
      { icon: 'sticker', name: '스티커판', open: 'records', detail: counted(records.length, `${records.length}장 모음`) },
      { icon: 'book', name: '학습 진단 다시 하기', open: 'retest', detail: LEVELS[level] || NOTHING_YET },
      { icon: 'paw', name: '숲 친구', open: 'friends', detail: friend.species || NOTHING_YET },
      { icon: 'mic', name: '음성 기능', open: 'speech', detail: speech?.provider === 'azure' ? 'Azure 음성' : '이 기기 음성' },
    ]],
    ['계정', [
      accountEnabled && { icon: 'guardian', name: '보호자 계정', open: guardian.token ? 'guardianAccount' : 'login',
        detail: guardian.token ? guardian.email : '로그인 안 함' },
      // Only on a server that requires consent (GET /auth/consent required).
      accountEnabled && guardian.token && guardian.consent?.required && { icon: 'lock', name: '개인정보·권한', open: 'privacy',
        detail: mediaSummary(media) || NOTHING_YET },
    ]],
  ]
  return (
    <div className="forest-panel-groups">
      {accountEnabled && !guardian.token && guardian.loginNeeded && (
        <div className="forest-login-note">
          <p>로그인하면 학습 기록이 저장돼요</p>
          <button type="button" className="forest-panel-primary" onClick={() => onOpen('login')}>로그인</button>
        </div>
      )}
      {groups.map(([title, items]) => {
        const shown = items.filter(Boolean)
        return shown.length > 0 && (
          <section key={title} className="forest-panel-group" aria-label={title}>
            <h3>{title}</h3>
            <div className={'forest-panel-tiles' + (title === '학습 및 설정' ? ' guardian-main-tiles' : '')}>
              {shown.map((item) => (
                // A group of one (보호자 계정 without 개인정보·권한) is one low row across the panel.
                <MenuTile key={item.name} icon={item.icon} detail={item.detail} wide={shown.length === 1}
                  onClick={() => onOpen(item.open)}>
                  {item.name}
                </MenuTile>
              ))}
            </div>
          </section>
        )
      })}
      {accountEnabled && guardian.token && (
        <div className="forest-signout">
          {leaving ? (
            <>
              <p className="forest-panel-note" role="status">로그아웃할까요?</p>
              <div className="forest-panel-actions">
                <button type="button" className="forest-panel-secondary" onClick={onSignOut}>로그아웃</button>
                <button type="button" className="forest-panel-link" onClick={() => setLeaving(false)} autoFocus>취소</button>
              </div>
            </>
          ) : (
            <button type="button" className="forest-panel-secondary" onClick={() => setLeaving(true)}>로그아웃</button>
          )}
        </div>
      )}
    </div>
  )
}

// start: 첫 방문의 '계정 없이 시작하기' 이메일 입력 — 보호자 로그인과 같은 틀(.is-start, 플로팅 라벨, 아래 작은 링크).
function Account({ initialEmail, signup, start = false, onAccountDone, onDraft, onLogin }) {
  const [email, setEmail] = useState(initialEmail)
  const [error, setError] = useState('')
  const input = useRef(null)
  const fieldId = useId()

  function submit(event) {
    event.preventDefault()
    if (!input.current.validity.valid) {
      setError('이메일 주소를 확인해 주세요.')
      input.current.focus()
      return
    }
    onAccountDone(input.current.value.trim())
  }

  const field = (
        <input
          id={fieldId}
          ref={input}
          type="email"
          inputMode="email"
          autoComplete="email"
          autoCapitalize="none"
          spellCheck="false"
          aria-label={start ? undefined : '보호자 이메일'}
          placeholder={start ? ' ' : '이메일 주소'}
          required
          maxLength={254}
          value={email}
          aria-invalid={!!error}
          aria-describedby={error ? fieldId + '-purpose ' + fieldId + '-error' : fieldId + '-purpose'}
          onChange={(event) => {
            setEmail(event.target.value)
            onDraft?.(event.target.value)
            setError('')
          }}
        />
  )
  return (
    <>
      <p className={'forest-panel-note' + (start ? ' forest-start-note' : '')} id={fieldId + '-purpose'}>
        {start ? '보호자 메뉴에서 학습 리포트를 보낼 주소예요.'
          : signup ? '보호자 설정에서 이 주소로 학습 리포트를 보낼 수 있어요.' : '학습 리포트를 받을 이메일을 입력해 주세요.'}
      </p>
      <form className={'forest-account-form' + (start ? ' forest-login-start' : '')} noValidate onSubmit={submit}>
        {start ? (
          <div className="forest-float-field">
            {field}
            <label htmlFor={fieldId}>이메일</label>
          </div>
        ) : field}
        {error && (
          <p className="forest-field-error" role="alert" id={fieldId + '-error'}>
            {error}
          </p>
        )}
        <button type="submit" className="forest-panel-primary">
          {signup ? '다음' : '저장'}{!start && <> <Icon name="next" size={18} /></>}
        </button>
      </form>
      {/* First visit with a server: a guardian with an account signs in instead of typing an email. */}
      {onLogin && (start ? (
        <p className="forest-start-links">
          <button type="button" className="forest-panel-link" onClick={onLogin}>이미 계정이 있어요</button>
        </p>
      ) : (
        <button type="button" className="forest-panel-link" onClick={onLogin}>이미 계정이 있어요</button>
      ))}

    </>
  )
}

function dateLabel(value) {
  const date = new Date(String(value) + 'T12:00:00')
  if (Number.isNaN(date.getTime())) return String(value)
  return new Intl.DateTimeFormat('ko-KR', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(date)
}

// "11월 20일" under each sticker.
function shortDate(value) {
  const date = new Date(String(value) + 'T12:00:00')
  return Number.isNaN(date.getTime()) ? String(value) : `${date.getMonth() + 1}월 ${date.getDate()}일`
}

// Stickers are only shown here (no review from this panel). Like the child's sticker board: a cream board
// with round stickers (.stamp.filled), five a row, newest first, the date under each. The last row is filled
// with empty paw slots. Many stickers scroll inside the board only.
const BOARD_ROW = 5
function RecordBook({ records }) {
  const ordered = [...records].sort((a, b) => String(b.date).localeCompare(String(a.date)))
  const empty = Math.max(BOARD_ROW, Math.ceil(ordered.length / BOARD_ROW) * BOARD_ROW) - ordered.length
  return (
    <>
      {ordered.length > 0 && (
        <p className="dashboard-line forest-sticker-count">모은 스티커 <strong>{ordered.length}장</strong></p>
      )}
      <div className="forest-sticker-board">
        <ul className="forest-sticker-grid" aria-label="모은 스티커">
          {ordered.map((record, index) => (
            <li key={record.date + '-' + index} aria-label={record.topic + ' 스티커 · ' + dateLabel(record.date)}>
              <span className="stamp filled" aria-hidden="true">
                <Sprout />
                <span>{record.topic}</span>
              </span>
              <time dateTime={record.date} aria-hidden="true">{shortDate(record.date)}</time>
            </li>
          ))}
          {Array.from({ length: empty }, (_, i) => (
            <li key={'empty-' + i} aria-hidden="true">
              <span className="stamp"><PawPrint /></span>
            </li>
          ))}
        </ul>
        {ordered.length === 0 && <p className="forest-sticker-empty">아직 모은 스티커가 없어요.</p>}
      </div>
    </>
  )
}

const topicIdOf = (label) => topics.find((t) => t.label === label)?.id

function LearningReport({ records, recipient, onOpen }) {
  const ordered = [...records].sort((a, b) => b.date.localeCompare(a.date))
  const recent = ordered.slice(0, REPORT_WALKS)
  const week = periodFor('week')
  const weekly = ordered.filter(({ date }) => date >= week.from && date <= week.to)
  const recordLine = ({ date, topic }) => dateLabel(date) + ' · ' + topic + ' 산책 완료'
  const mailTo = (subject, lines) =>
    'mailto:' + encodeURIComponent(recipient).replace('%40', '@') +
    '?subject=' + encodeURIComponent(subject) +
    '&body=' + encodeURIComponent(lines.join('\n'))
  const title = '두들 학습 리포트'
  const rows = recent.map(recordLine)
  const mail = mailTo(title, [
    title,
    '',
    '최근 마친 산책',
    ...rows,
    '',
    '각 산책에서 감정을 알아보고 표정과 몸짓을 연습한 뒤, 동화 속에서 행동을 골라 보았어요.',
  ])
  const weeklyTitle = '두들 주간 학습 리포트'
  const weeklyMail = mailTo(weeklyTitle, [
    weeklyTitle,
    week.name,
    '',
    weekly.length ? '이번 주 마친 산책 ' + weekly.length + '회' : '이번 주에 마친 산책이 없어요.',
    ...weekly.map(recordLine),
  ])
  return (
    <>
      {recent.length ? (
        <>
          <p className="forest-panel-note">최근 마친 산책 {recent.length}회의 기록이에요.</p>
          {/* Like the dashboard rows: date and the feeling as a chip in its colour. */}
          <ul className="report-walks">
            {recent.map((record, index) => (
              <li key={record.date + '-' + index} aria-label={rows[index]}>
                <span className="report-date" aria-hidden="true">{shortDate(record.date)}</span>
                <span className="report-chip" data-topic={topicIdOf(record.topic)} aria-hidden="true">{record.topic}</span>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="forest-panel-note">첫 산책을 마치면 이곳에서 학습 리포트를 보낼 수 있어요.</p>
      )}
      {recipient && (
        <p className="report-recipient">
          받을 주소 <strong>{recipient}</strong>
        </p>
      )}
      {recipient && recent.length > 0 && (
        <a className="forest-panel-primary report-mail" href={mail}>
          메일 앱에서 리포트 열기
        </a>
      )}
      <button type="button" className="forest-panel-secondary" onClick={() => onOpen('account')}>
        {recipient ? '받을 주소 바꾸기' : '받을 이메일 입력하기'}
      </button>
      {recipient ? (
        <a className="forest-panel-primary report-weekly" href={weeklyMail}>주간 리포트 받기</a>
      ) : (
        <button type="button" className="forest-panel-primary report-weekly" onClick={() => onOpen('account')}>
          주간 리포트 받기
        </button>
      )}
    </>
  )
}

const titles = {
  guardian: '보호자 설정',
  speech: '음성 기능',
  gate: '보호자 비밀번호',
  friends: '친구를 꾸며요',
  chooseFriend: '어떤 친구와 함께할까요?',
  friendHello: '숲 친구의 인사',
  portrait: '어떤 얼굴로 연습할까요?',
  account: '리포트 받을 주소',
  together: '부모님과 함께 있나요?',
  bringParent: '부모님을 불러 주세요',
  signup: '이메일 입력',
  report: '학습 리포트',
  records: '스티커판',
  rest: '잠깐 쉬어 가요',
  retest: '학습 진단을 다시 할까요?',
  login: '보호자 로그인',
  forgotPassword: '비밀번호 재설정',
  verifyEmail: '이메일 인증',
  consent: '개인정보 수집·이용 동의',
  privacy: '개인정보·권한',
  consentHistory: '동의 기록',
  withdraw: '개인정보 동의 철회',
  signupAccount: '보호자 계정 만들기',
  guardianAccount: '보호자 계정',
  dashboard: '학습 대시보드',
  deleteAccount: '계정과 기록 삭제',
}

const guardianDetails = new Set(['dashboard', 'report', 'records', 'retest', 'speech', 'guardianAccount'])

export function Panel(props) {
  if (!titles[props.mode]) return null
  return <PanelDialog {...props} />
}

function PanelDialog({
  mode,
  onboarding,
  signupGate = false,
  onClose,
  cardPortrait,
  onCardPortrait,
  friend,
  friends = [],
  onFriend,
  onChooseFirstFriend,
  onStartPlacement,
  onRetest,
  practiceLevel,
  canAdjustPractice,
  onPracticeLevel,
  onUnlock,
  records = [],
  onOpen,
  onAccountDone,
  signupEmail,
  onSignupDraft,
  recipient,
  returnFocusRef,
  guardian = {},
  accountEnabled = false,
  linkNote,
  onSignedIn,
  onVerify,
  pendingAccount,
  onVerified,
  onConsented,
  media,
  onReloadMedia,
  onWithdrawn,
  onEnsureChild,
  onSignOut,
  onExpired,
  onDeleted,
  onBack,
  level,
  speech = { provider: 'device' },
  speechServer = false,
  onSpeech,
  onSpeechConsent,
}) {
  const [dashboardKind, setDashboardKind] = useState('week')
  const [friendStage, setFriendStage] = useState('customize')
  const editingFriend = mode === 'friends'
  useLayoutEffect(() => {
    if (!editingFriend) setFriendStage('customize')
  }, [editingFriend])
  const greeting = '안녕! 나는 ' + (friend.familiar || friend.name) + '야. 나랑 같이 놀자!'
  // 단계가 있는 창(첫 방문 회원가입): 지금 단계의 제목과 ← (GuardianSignIn onStep). 창이 바뀌면 처음으로.
  const [stepView, setStepView] = useState(null)
  // 레이아웃 효과로 비운다: 안쪽 GuardianSignIn의 onStep(일반 효과)보다 먼저 돌아야 첫 단계 값이 지워지지 않는다.
  useLayoutEffect(() => setStepView(null), [mode])
  const title = mode === 'friendHello' ? greeting
    : stepView?.title || (onboarding && mode === 'signupAccount' ? '계정 만들기' : titles[mode])
  useNarration(mode === 'together' ? '반가워요! 지금 부모님과 함께 있나요?'
    : mode === 'bringParent' ? '괜찮아요. 부모님을 부르고, 함께 시작해요.'
    : mode === 'signup' ? '부모님 이메일 주소를 입력해 주세요.'
    : mode === 'chooseFriend' || mode === 'portrait' ? titles[mode]
    : mode === 'friendHello' ? greeting : '')
  // 첫 방문의 보호자 창(로그인, 회원가입, 계정 없이 시작하기 이메일, 보호자 비밀번호): 같은 틀 .is-start
  const start = onboarding && (mode === 'login' || mode === 'signupAccount' || mode === 'signup' || mode === 'gate')
  // 회원가입 단계 점: 계정 → 아이 이름 → 동의(GuardianSignIn onStep) → 보호자 비밀번호(이 창)
  const steps = stepView?.step !== undefined ? stepView.step : mode === 'gate' && signupGate ? SIGNUP_STEPS - 1 : undefined
  const dialog = useRef(null)
  const heading = useRef(null)
  const titleId = useId()
  // 회원가입 단계가 바뀌면 단계 점 아래 내용(제목·입력칸·버튼)만 0.22초 동안 살짝 옆에서 들어오며 나타난다.
  // 앞으로 가면 오른쪽에서, 뒤로 가면 왼쪽에서. 창을 처음 열 때와 움직임 줄이기 설정에서는 하지 않는다.
  const shownStep = useRef(steps)
  useLayoutEffect(() => {
    const before = shownStep.current
    shownStep.current = steps
    if (steps === undefined || before === undefined || before === steps) return
    if (globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const from = steps > before ? '12px' : '-12px'
    for (const part of dialog.current?.children ?? []) {
      if (part.classList.contains('forest-signup-top')) continue
      part.animate?.([{ opacity: 0, transform: `translateX(${from})` }, { opacity: 1, transform: 'none' }],
        { duration: 220, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' })
    }
  }, [steps])
  useLayoutEffect(() => {
    const element = dialog.current
    const trigger = document.activeElement
    const oldOverflow = document.body.style.overflow
    if (!element.open) element.showModal()
    document.body.style.overflow = 'hidden'
    return () => {
      element.close()
      document.body.style.overflow = oldOverflow
      const target = returnFocusRef?.current || trigger
      if (target?.isConnected && typeof target.focus === 'function')
        target.focus({ preventScroll: true })
    }
  }, [returnFocusRef])
  useLayoutEffect(() => {
    heading.current?.focus({ preventScroll: true })
    dialog.current.scrollTop = 0
  }, [mode, stepView?.title])

  function wrapFocus(event) {
    if (event.key !== 'Tab') return
    const controls = Array.from(
      dialog.current.querySelectorAll('button:enabled, input:enabled, select:enabled, a[href], [tabindex="0"]'),
    ).filter((control) => control.getClientRects().length > 0)
    if (!controls.length) return
    // Safari's default Tab order can skip buttons, including the first one after the heading.
    const current = controls.indexOf(document.activeElement)
    const next = event.shiftKey
      ? current <= 0
        ? controls.length - 1
        : current - 1
      : (current + 1) % controls.length
    event.preventDefault()
    controls[next].focus()
  }
  return (
    <dialog
      ref={dialog}
      className={'forest-panel is-' + mode + (start ? ' is-start' : '')
        + (guardianDetails.has(mode) ? ' is-guardian-detail' : '')
        + (editingFriend ? ' precheck-form adventure-stage-' + friendStage : '')}
      aria-labelledby={titleId}
      onKeyDown={wrapFocus}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
    >
      {/* 회원가입 단계 창: 위쪽 단계 점 SIGNUP_STEPS개(지금 단계만 진한 초록) */}
      {steps !== undefined && (
        <div className="forest-signup-top">
          <ol className="forest-step-dots" aria-label={'회원가입 ' + (steps + 1) + ' / ' + SIGNUP_STEPS + '단계'}>
            {Array.from({ length: SIGNUP_STEPS }, (_, dot) => <li key={dot} aria-current={dot === steps ? 'step' : undefined} />)}
          </ol>
        </div>
      )}
      {editingFriend ? (
        <>
          <button className="forest-panel-iconbtn forest-friend-close" type="button" onClick={onClose} aria-label="닫기">
            <Icon name="close" />
          </button>
          <LearningAdventure stage={friendStage} onStage={setFriendStage} labelId={titleId}
            initialFriend={friend}
            onStart={({ friendId, friendHeadwear, friendCharm, friendNickname }) => onFriend(friendId, {
              headwear: friendHeadwear, charm: friendCharm, nickname: friendNickname,
            })} />
        </>
      ) : <div className="forest-panel-head">
        {(stepView?.back || onBack) && (
          <button className="forest-panel-iconbtn forest-panel-back" type="button" onClick={stepView?.back || onBack} aria-label="뒤로 가기">
            <Icon name="back" />
          </button>
        )}
        <h2 ref={heading} id={titleId} tabIndex="-1">
          {title}
        </h2>
        {mode !== 'rest' && (
          <button
            className="forest-panel-iconbtn"
            type="button"
            onClick={onClose}
            aria-label="닫기"
          >
            <Icon name="close" />
          </button>
        )}
      </div>}
      {mode === 'dashboard' && guardian.token && guardian.profileId && (
        <div className="dashboard-controls"><PeriodToggle kind={dashboardKind} onChange={setDashboardKind} /></div>
      )}
      {mode === 'portrait' && (
        <div className="forest-portrait-choices">
          {['boy', 'girl'].map((portrait) => (
            <button type="button" className="forest-panel-secondary" key={portrait}
              aria-pressed={(cardPortrait === 'girl' ? 'girl' : 'boy') === portrait}
              onClick={() => onCardPortrait(portrait)}>
              <img src={import.meta.env.BASE_URL + 'art/cards/' + (portrait === 'girl' ? 'girl-' : '') + 'joy.webp'} alt="" />
              <span>{portrait === 'girl' ? '여자아이' : '남자아이'}</span>
              {(cardPortrait === 'girl' ? 'girl' : 'boy') === portrait && (
                <span className="studio-choice-check" aria-hidden="true">✓</span>
              )}
            </button>
          ))}
        </div>
      )}
      {mode === 'friendHello' && (
        <>
          <GuidePortrait friend={friend} className="forest-greeting-friend" />
          <button type="button" className="forest-panel-primary" onClick={onStartPlacement}>
            함께 시작하기 <Icon name="next" size={18} />
          </button>
          <button type="button" className="forest-panel-link" onClick={() => onOpen('chooseFriend')}>
            다른 친구 고르기
          </button>
        </>
      )}
      {mode === 'chooseFriend' && (
        <div className="forest-friend-choices">
          {friends.map((animal) => (
            <button type="button" className="forest-panel-secondary" key={animal.id}
              aria-label={animal.species + ' ' + animal.name}
              onClick={() => onChooseFirstFriend(animal.id)}
            >
              <FriendLook friend={animal} alt="" />
              <span>{animal.name}</span>
            </button>
          ))}
        </div>
      )}
      {mode === 'together' && (
        <div className="forest-portrait-choices parent-choices">
          <button type="button" className="forest-panel-secondary" onClick={() => onOpen('signup')}>
            <img src={import.meta.env.BASE_URL + 'art/parent-together.png'} alt="" />
            <span>함께 있어요</span>
          </button>
          <button type="button" className="forest-panel-secondary" onClick={() => onOpen('bringParent')}>
            <img src={import.meta.env.BASE_URL + 'art/parent-alone.png'} alt="" />
            <span>혼자 있어요</span>
          </button>
        </div>
      )}
      {mode === 'bringParent' && (
        <GuidePortrait friend={friend} className="parent-prompt-guide" />
      )}
      {mode === 'bringParent' && (
        <button type="button" className="forest-panel-primary" onClick={() => onOpen('signup')}>부모님이 오셨어요</button>
      )}
      {mode === 'gate' && <GuardianGate onUnlock={onUnlock} />}
      {mode === 'guardian' && <Guardian {...{ onOpen, onSignOut, guardian, accountEnabled, records, level, friend, media, speech }} />}
      {mode === 'privacy' && (
        <GuardianPrivacy guardian={guardian} media={media} onReload={onReloadMedia} onSpeechConsent={onSpeechConsent}
          onOpen={onOpen} onExpired={onExpired} />
      )}
      {mode === 'consentHistory' && <GuardianConsentHistory guardian={guardian} onExpired={onExpired} />}
      {mode === 'withdraw' && <GuardianWithdraw {...{ guardian, onWithdrawn, onOpen, onExpired }} />}
      {(mode === 'login' || mode === 'signupAccount') && (
        <GuardianSignIn key={mode} signup={mode === 'signupAccount'} onboarding={onboarding}
          start={start} accountEnabled={accountEnabled} onStep={setStepView} speechAzure={speech.provider === 'azure'} onOpen={onOpen} onSignedIn={onSignedIn} onVerify={onVerify}
          initialEmail={guardian.email || recipient || signupEmail} />
      )}
      {mode === 'consent' && <GuardianConsent guardian={guardian} onAccepted={onConsented} onExpired={onExpired} />}
      {mode === 'verifyEmail' && <GuardianVerifyEmail account={pendingAccount} onSignedIn={onVerified} onOpen={onOpen} />}
      {mode === 'forgotPassword' && <GuardianResetPassword initialEmail={guardian.email || recipient || signupEmail} onOpen={onOpen} />}
      {mode === 'guardianAccount' && <GuardianAccountInfo {...{ guardian, linkNote, onSignOut, onOpen }} />}
      {mode === 'deleteAccount' && <GuardianDeleteAccount {...{ guardian, onOpen, onDeleted, onExpired }} />}
      {mode === 'dashboard' && <GuardianDashboard key={dashboardKind} {...{ guardian, onOpen, onExpired, onEnsureChild, media }} kind={dashboardKind} />}
      {(mode === 'account' || mode === 'signup') && (
        <Account
          key={mode}
          initialEmail={mode === 'signup' ? signupEmail : recipient}
          onDraft={mode === 'signup' ? onSignupDraft : undefined}
          signup={mode === 'signup'}
          start={start}
          onAccountDone={onAccountDone}
          onLogin={mode === 'signup' && accountEnabled && !guardian.token ? () => onOpen('login') : undefined}
        />
      )}
      {mode === 'report' && <LearningReport {...{ records, recipient, onOpen }} />}
      {mode === 'records' && <RecordBook records={records} onOpen={onOpen} />}
      {mode === 'speech' && (
        <SpeechChoice speech={speech} available={speechServer} onSpeech={onSpeech} />
      )}
      {mode === 'retest' && (
        <>
          <p className="forest-panel-note">
            짧은 안내를 듣거나 보고 그림 두 장 중 하나를 고르는 놀이예요. 처음에는 아이와 함께 해 보세요.
          </p>
          <p className="forest-panel-note">기본은 마음 낱말 두 개를, 확장은 비슷한 낱말도 함께 살펴봐요.</p>
          {canAdjustPractice ? (
            <div className="forest-portrait-choices forest-practice-level" role="group" aria-label="학습 난이도">
              <button className="forest-panel-secondary" type="button" aria-pressed={practiceLevel === 'basic'} onClick={() => onPracticeLevel('basic')}>기본</button>
              <button className="forest-panel-secondary" type="button" aria-pressed={practiceLevel === 'expand'} onClick={() => onPracticeLevel('expand')}>확장</button>
            </div>
          ) : <p className="forest-panel-note">산책을 마친 뒤 난이도를 바꿀 수 있어요.</p>}
          <button className="forest-panel-primary" type="button" onClick={onRetest} disabled={!canAdjustPractice}>
            준비 놀이 다시 하기 <Icon name="next" size={18} />
          </button>
        </>
      )}
      {mode === 'rest' && (
        <>
          <picture className="forest-rest-lion">
            <source media="(prefers-reduced-motion: reduce)" srcSet={import.meta.env.BASE_URL + 'art/rest-lion-still.webp'} />
            <img src={import.meta.env.BASE_URL + 'art/rest-lion.gif'} alt="" width={420} height={415} />
          </picture>
          <button className="forest-panel-primary" type="button" onClick={onClose}>
            <Play aria-hidden="true" /> 이어서 하기
          </button>
        </>
      )}
    </dialog>
  )
}

export default Panel

// 음성 기능: the guardian chooses where the child's voice is turned into text. Azure sends the voice to
// Microsoft, so it needs a clear explanation and an explicit agreement. Not verified on an iPad yet.
function SpeechChoice({ speech, available, onSpeech }) {
  const [agree, setAgree] = useState(false)
  const azure = speech.provider === 'azure'
  return (
    <div className="forest-speech-content" role="region" aria-label="음성 기능 안내" tabIndex={0}>
      <p className="forest-panel-note">
        동화 대화에서 ‘말로 답하기’를 누르면 마이크를 써요. 어디에서 말을 글자로 바꿀지 골라 주세요.
      </p>
      <p className="forest-panel-note">
        읽어 주기는 서버에 Azure 음성이 있으면 늘 Azure 목소리로 해요. 앱의 안내와 동화 문장만 보내요.
      </p>
      <div className="forest-speech-options">
        <section className="forest-panel-group" aria-label="이 기기에서 인식">
          <h3>이 기기에서 인식{!azure && ' (사용 중)'}</h3>
          <p className="forest-panel-note">
            목소리를 이 기기 안에서만 글자로 바꿔요. 밖으로 보내지 않아요. 기기에 따라 말로 답하기가 보이지 않을 수 있어요.
          </p>
          {azure && (
            <button type="button" className="forest-panel-secondary" onClick={() => onSpeech?.('device')}>
              이 기기 인식으로 바꾸기
            </button>
          )}
        </section>
        <section className="forest-panel-group" aria-label="Azure 음성 인식과 읽어 주기">
          <h3>Azure 음성 인식과 읽어 주기{azure && (available ? ' (사용 중)' : ' (서버 연결 안 됨)')}</h3>
          <p className="forest-panel-note">
            ‘말로 답하기’를 누른 동안의 목소리가 Microsoft Azure로 전송되어 글자로 바뀌어요.
            목소리와 인식된 문장은 두들에 저장하지 않아요. 인식된 문장 중 보기와 다른 말은 개인정보를
            가린 뒤 대화 기록에 남아요.
          </p>
          <p className="forest-panel-note">아직 아이패드에서 확인하지 않은 기능이에요. 잘 안 되면 화면의 문구를 눌러 계속할 수 있어요.</p>
          {!available ? (
            <p className="forest-panel-note" role="status">지금은 서버에 Azure 음성 기능이 설정되어 있지 않아요.</p>
          ) : !azure && (
            <>
              <label className="forest-panel-check">
                <input type="checkbox" checked={agree} onChange={(event) => setAgree(event.target.checked)} />
                아이 목소리가 Microsoft Azure로 전송되는 것을 이해하고 동의해요.
              </label>
              <button type="button" className="forest-panel-primary" disabled={!agree} onClick={() => onSpeech?.('azure', true)}>
                Azure 음성 사용하기
              </button>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
