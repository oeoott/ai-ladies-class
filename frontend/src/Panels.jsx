import { useNarration } from './narration.js'
import { GuidePortrait } from './PaintedFriend.jsx'
import { FriendLook } from './FriendLook.jsx'
import { GuardianGate } from './GuardianGate.jsx'
import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { PawPrint, Sprout } from 'lucide-react'
import { FriendStudio } from './FriendStudio.jsx'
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

function Guardian({ onOpen, onSignOut, cardPortrait, guardian, accountEnabled, records, level, friend, media }) {
  // 로그아웃 at the bottom, apart from the tiles, once signed in; asks once before it signs out.
  const [leaving, setLeaving] = useState(false)
  const week = useWeekWalks(accountEnabled ? guardian : {}, records)
  const recent = Math.min(records.length, REPORT_WALKS)
  const groups = [
    ['아이 학습', [
      accountEnabled && { icon: 'chart', name: '학습 대시보드', open: 'dashboard', detail: week === null ? null : counted(week, `이번 주 ${week}번`) },
      { icon: 'letter', name: '학습 리포트', open: 'report', detail: counted(recent, `최근 ${recent}회`) },
      { icon: 'sticker', name: '스티커판', open: 'records', detail: counted(records.length, `${records.length}장 모음`) },
      { icon: 'book', name: '학습 진단 다시 하기', open: 'retest', detail: LEVELS[level] || NOTHING_YET },
    ]],
    ['꾸미기', [
      { icon: 'paw', name: '숲 친구', open: 'friends', detail: friend.species || NOTHING_YET },
      { icon: 'faceCard', name: '표정 카드', open: 'portrait', detail: cardPortrait === 'girl' ? '여자아이' : '남자아이' },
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
          <section key={title} className="forest-panel-group">
            <h3>{title}</h3>
            <div className="forest-panel-tiles">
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

function Account({ initialEmail, signup, onAccountDone, onDraft, onLogin }) {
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

  return (
    <>
      <p className="forest-panel-note" id={fieldId + '-purpose'}>
        {signup ? '이메일로 매일 학습 리포트를 보내드릴게요' : '학습 리포트를 받을 이메일을 입력해 주세요.'}
      </p>
      <form className="forest-account-form" noValidate onSubmit={submit}>
        <input
          id={fieldId}
          ref={input}
          type="email"
          inputMode="email"
          autoComplete="email"
          autoCapitalize="none"
          spellCheck="false"
          aria-label="보호자 이메일"
          placeholder="이메일 주소"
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
        {error && (
          <p className="forest-field-error" role="alert" id={fieldId + '-error'}>
            {error}
          </p>
        )}
        <button type="submit" className="forest-panel-primary">
          {signup ? '다음' : '저장'} <Icon name="next" size={18} />
        </button>
      </form>
      {/* First visit with a server: a guardian with an account signs in instead of typing an email. */}
      {onLogin && (
        <button type="button" className="forest-panel-link" onClick={onLogin}>이미 계정이 있어요</button>
      )}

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
  const recent = [...records].sort((a, b) => b.date.localeCompare(a.date)).slice(0, REPORT_WALKS)
  const title = '마음숲 학습 리포트'
  const rows = recent.map((record) => dateLabel(record.date) + ' · ' + record.topic + ' 산책 완료')
  const body = [
    title,
    '',
    '최근 마친 산책',
    ...rows,
    '',
    '각 산책에서 감정을 알아보고 표정과 몸짓을 연습한 뒤, 동화 속에서 행동을 골라 보았어요.',
  ].join('\n')
  const mail =
    'mailto:' +
    encodeURIComponent(recipient).replace('%40', '@') +
    '?subject=' +
    encodeURIComponent(title) +
    '&body=' +
    encodeURIComponent(body)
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
    </>
  )
}

const titles = {
  guardian: '보호자 설정',
  gate: '보호자 비밀번호',
  friends: '나의 숲 친구 만들기',
  chooseFriend: '어떤 친구와 함께할까요?',
  friendHello: '숲 친구의 인사',
  portrait: '어떤 얼굴로 연습할까요?',
  account: '리포트 받을 주소',
  together: '부모님과 함께 있나요?',
  bringParent: '부모님을 불러 주세요',
  signup: '부모님 이메일',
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

export function Panel(props) {
  if (!titles[props.mode]) return null
  return <PanelDialog {...props} />
}

function PanelDialog({
  mode,
  onClose,
  cardPortrait,
  onCardPortrait,
  friend,
  friends = [],
  onFriend,
  onChooseFirstFriend,
  onStartPlacement,
  onRetest,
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
}) {
  const [dashboardKind, setDashboardKind] = useState('week')
  const greeting = '안녕! 나는 ' + (friend.familiar || friend.name) + '야. 나랑 같이 놀자!'
  const title = mode === 'friendHello' ? greeting
    : titles[mode]
  useNarration(mode === 'together' ? '반가워요! 지금 부모님과 함께 있나요?'
    : mode === 'bringParent' ? '괜찮아요. 부모님을 부르고, 함께 시작해요.'
    : mode === 'chooseFriend' || mode === 'portrait' ? titles[mode]
    : mode === 'friendHello' ? greeting : '')
  const dialog = useRef(null)
  const heading = useRef(null)
  const titleId = useId()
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
  }, [mode])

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
      className={'forest-panel is-' + mode}
      aria-labelledby={titleId}
      onKeyDown={wrapFocus}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
    >
      <div className="forest-panel-head">
        {onBack && (
          <button className="forest-panel-iconbtn forest-panel-back" type="button" onClick={onBack} aria-label="뒤로 가기">
            <Icon name="back" />
          </button>
        )}
        <h2 ref={heading} id={titleId} tabIndex="-1">
          {title}
        </h2>
        {mode === 'dashboard' && guardian.token && guardian.profileId && (
          <PeriodToggle kind={dashboardKind} onChange={setDashboardKind} />
        )}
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
      </div>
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
      {mode === 'friends' && <FriendStudio friend={friend} friends={friends} onFriend={onFriend} />}
      {(mode === 'together' || mode === 'bringParent') && (
        <GuidePortrait friend={friend} className="parent-prompt-guide" />
      )}
      {mode === 'together' && (
        <div className="forest-panel-menu">
          <button type="button" className="forest-panel-primary" onClick={() => onOpen('signup')}>함께 있어요</button>
          <button type="button" className="forest-panel-secondary" onClick={() => onOpen('bringParent')}>혼자 있어요</button>
        </div>
      )}
      {mode === 'bringParent' && (
        <button type="button" className="forest-panel-primary" onClick={() => onOpen('signup')}>부모님이 오셨어요</button>
      )}
      {mode === 'gate' && <GuardianGate onUnlock={onUnlock} />}
      {mode === 'guardian' && <Guardian {...{ onOpen, onSignOut, cardPortrait, guardian, accountEnabled, records, level, friend, media }} />}
      {mode === 'privacy' && (
        <GuardianPrivacy guardian={guardian} media={media} onReload={onReloadMedia}
          onOpen={onOpen} onExpired={onExpired} />
      )}
      {mode === 'consentHistory' && <GuardianConsentHistory guardian={guardian} onExpired={onExpired} />}
      {mode === 'withdraw' && <GuardianWithdraw {...{ guardian, onWithdrawn, onOpen, onExpired }} />}
      {(mode === 'login' || mode === 'signupAccount') && (
        <GuardianSignIn key={mode} signup={mode === 'signupAccount'} onOpen={onOpen} onSignedIn={onSignedIn} onVerify={onVerify}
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
          onAccountDone={onAccountDone}
          onLogin={mode === 'signup' && accountEnabled && !guardian.token ? () => onOpen('login') : undefined}
        />
      )}
      {mode === 'report' && <LearningReport {...{ records, recipient, onOpen }} />}
      {mode === 'records' && <RecordBook records={records} />}
      {mode === 'retest' && (
        <>
          <p className="forest-panel-note">
            그림을 보고 감정 단어를 골라요. 놀이가 끝나면 다음 학습의 단어 난이도가 달라질 수
            있어요.
          </p>
          <button className="forest-panel-primary" type="button" onClick={onRetest}>
            학습 진단 시작 <Icon name="next" size={18} />
          </button>
        </>
      )}
      {mode === 'rest' && (
        <>
          <div className="forest-rest-symbol" aria-hidden="true">
            <Icon name="leaf" size={40} />
          </div>
          <button className="forest-panel-primary" type="button" onClick={onClose}>
            이어서 하기 <Icon name="next" size={18} />
          </button>
        </>
      )}
    </dialog>
  )
}

export default Panel
