// Guardian account screens inside the existing guardian panel: sign-in, account, dashboard.
// One guardian account has one child; it is set automatically on sign-up and sign-in (App.jsx).
// They only appear when VITE_API_URL is set. Children never see them; the PIN gate comes first.
import { useEffect, useId, useRef, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { Icon } from './PanelIcon.jsx'
import { api } from './api.js'
import { needsConsent } from './guardian.js'
import { requiredAgreed } from './signupConsent.js'
import { CONSENT_CONTACT, CONSENT_TEXT } from './consentText.js'
import { mediaOffLine } from './mediaAccess.js'
import {
  PERIODS, barWidth, emotionRows, hasRecords, monthCalendar, monthChart, monthKey, monthTotals, periodFor, practiceEmotion,
  replayLine, stickerDots, storyLine, walkLine,
} from './dashboard.js'

const OFFLINE = '지금은 연결할 수 없어요. 잠시 뒤 다시 해 주세요.'
const SERVER = '지금은 처리하지 못했어요. 잠시 뒤 다시 해 주세요.'

// When a guardian request did not work: no answer (network, timeout) is the only case that says it cannot
// connect; a server answer shows the server's reason, or a plain retry line.
export function problem(result, fallback = SERVER) {
  if (!result || result.status === 0) return OFFLINE
  return result.error?.message || fallback
}
const NO_MAIL = '지금은 메일을 보낼 수 없어요. 잠시 후 다시 시도해 주세요.'
const TOO_MANY = '요청이 너무 많아요. 잠시 후 다시 시도해 주세요.'
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

// Codes sent by mail: six digits. Spaces from a pasted mail line are dropped as they come in.
const CODE = /^[0-9]{6}$/
export const cleanCode = (value) => value.replace(/\s+/g, '')
const EXPIRED = '코드를 다시 받아 주세요.'
// What a 400 on a code means: CODE_EXPIRED (15 minutes passed, 5 wrong tries, or used) needs a new code.
const codeProblem = (result) => (result.error?.code === 'CODE_EXPIRED' ? 'expired' : 'wrong')

function CodeField({ id, label, error, value, onChange }) {
  return (
    <Field id={id} label={label} error={error} inputMode="numeric" autoComplete="one-time-code" autoCapitalize="none"
      spellCheck="false" maxLength={16} value={value} onChange={(event) => onChange(cleanCode(event.target.value))} />
  )
}

function Field(props) {
  return props.floating ? <FloatField {...props} /> : <PlainField {...props} />
}

// 플로팅 라벨: 라벨이 칸 안의 흐린 글자로 있다가, 칸을 누르거나 내용이 있으면 작아지며 테두리 위로 올라간다
// (placeholder=' '로 :placeholder-shown을 써서 CSS만으로 판단). 비밀번호 칸은 오른쪽 끝 눈 버튼으로 보이기·숨기기.
function FloatField({ id, label, error, floating, type, ...props }) {
  const [shown, setShown] = useState(false)
  const secret = type === 'password'
  return (
    <div className={'forest-float-field' + (secret ? ' has-reveal' : '')}>
      <input id={id} aria-invalid={Boolean(error)} placeholder=" " type={secret && shown ? 'text' : type} {...props} />
      <label htmlFor={id}>{label}</label>
      {secret && (
        <button type="button" className="forest-reveal" aria-controls={id} aria-pressed={shown}
          aria-label={shown ? '비밀번호 숨기기' : '비밀번호 보기'} onClick={() => setShown(!shown)}>
          {shown ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
        </button>
      )}
    </div>
  )
}

function PlainField({ id, label, error, floating, ...props }) {
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-invalid={Boolean(error)} {...props} />
    </>
  )
}

// --- 가입 동의 (회원가입 3단계): 맨 위 전체 동의, 아래 항목별 체크. '보기'를 누르면 자세한 내용이 아래로 펼쳐진다.
// 본문은 consentText.js (docs/consent.md와 같은 내용).
function SignupConsent({ value, onChange }) {
  const [open, setOpen] = useState(null)
  const id = useId()
  const all = CONSENT_TEXT.every((item) => value[item.name])
  return (
    <div className="forest-signup-consent">
      <label className="forest-consent-all" htmlFor={id + '-all'}>
        <input id={id + '-all'} type="checkbox" checked={all}
          onChange={(event) => onChange(Object.fromEntries(CONSENT_TEXT.map((item) => [item.name, event.target.checked])))} />
        <span>전체 동의</span>
      </label>
      <ul className="forest-consent-list">
        {CONSENT_TEXT.map((item) => (
          <li key={item.name}>
            <div className="forest-consent-row">
              <label htmlFor={id + '-' + item.name}>
                <input id={id + '-' + item.name} type="checkbox" checked={value[item.name]}
                  onChange={(event) => onChange({ ...value, [item.name]: event.target.checked })} />
                <span><strong>{item.required ? '[필수]' : '[선택]'}</strong> {item.label}</span>
              </label>
              <button type="button" className="forest-panel-link forest-consent-more" aria-expanded={open === item.name}
                aria-controls={id + '-' + item.name + '-detail'} onClick={() => setOpen(open === item.name ? null : item.name)}>
                보기
              </button>
            </div>
            {open === item.name && (
              <div className="forest-consent-detail" id={id + '-' + item.name + '-detail'}>
                {item.detail.map((line) => <p key={line}>{line}</p>)}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

// --- 보호자 로그인 · 보호자 계정 만들기 ---
// start: 첫 방문의 보호자 창 (Panels.jsx .is-start, 세 창이 같은 틀). 로그인: 이메일 → 비밀번호 → 로그인 →
// '회원가입 · 계정 없이 시작하기'. 회원가입은 단계로 나눈다: 1단계 '계정 만들기'(이메일, 비밀번호 (8자 이상) → 다음,
// 아래 '이미 계정이 있어요') → 2단계 '아이 이름을 알려 주세요'(아이 이름 → 다음) → 3단계 '개인정보 동의'(전체 동의,
// 항목별 체크와 보기 → 가입하기, 필수 둘을 체크해야 켜진다). 받은 동의는 가입(또는 인증) 직후 계정에 저장한다
// (signupConsent.js). 단계 제목과 ←는 onStep으로 창(Panels.jsx)에 알린다. 입력칸은 모두 플로팅 라벨, 버튼에 화살표 없음, 자동 로그인 없음.
// 자동 로그인·비밀번호 재설정은 이 창에 두지 않는다 (비밀번호 재설정은 보호자 설정의 로그인 창에 그대로 있다).
// 서버 주소가 없으면(accountEnabled false) 로그인·회원가입 없이 '계정 없이 시작하기'만 보인다 (예전 시작 팝업과 같다).
export function GuardianSignIn({ signup, onboarding, start = false, accountEnabled = true, initialEmail, onOpen, onSignedIn, onVerify,
  onStep, speechAzure = false }) {
  const steps = start && signup
  const [stage, setStage] = useState('account')
  const [email, setEmail] = useState(initialEmail || '')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [childName, setChildName] = useState('')
  // 음성 인식 동의는 보호자 메뉴 '음성 기능'(이 기기)과 같은 값에서 시작한다.
  const [consent, setConsent] = useState({ privacy: false, guardian: false, camera: false, azure_speech: speechAzure })
  const [remember, setRemember] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const id = useId()
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])
  // 2단계(아이 이름)에서는 창 제목과 ←(1단계로)를 바꾼다.
  useEffect(() => {
    if (!steps) return
    // step: 위쪽 단계 점(0 계정 만들기, 1 아이 이름, 2 동의)
    onStep?.(stage === 'child'
      ? { step: 1, title: '아이 이름을 알려 주세요', back: () => { setStage('account'); setError('') } }
      : stage === 'consent'
        ? { step: 2, title: '개인정보 동의', back: () => { setStage('child'); setError('') } }
        : { step: 0 })
  }, [steps, stage, onStep])

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const address = email.trim()
    const name = childName.trim()
    if (steps && stage === 'account') {
      if (!EMAIL.test(address)) return setError('이메일 주소를 확인해 주세요.')
      if (password.length < 8) return setError('비밀번호를 8자 이상 입력해 주세요.')
      if (confirm !== password) return setError('비밀번호가 서로 달라요.')
      setError('')
      return setStage('child')
    }
    if (onboarding && signup && !name) return setError('아이 이름을 입력해 주세요.')
    if (steps && stage === 'child') {
      setError('')
      return setStage('consent')
    }
    if (steps && !requiredAgreed(consent)) return setError('필수 항목에 모두 동의해 주세요.')
    if (!EMAIL.test(address)) return setError('이메일 주소를 확인해 주세요.')
    if (password.length < 8) return setError('비밀번호를 8자 이상 입력해 주세요.')
    setBusy(true)
    const result = await (signup ? api.signup(address, password) : api.login(address, password))
    if (!alive.current) return
    setBusy(false)
    const options = onboarding ? { remember, childName: signup ? name : '', ...(steps ? { consent } : {}) } : {}
    if (result.data?.token) return onSignedIn({ token: result.data.token, email: result.data.guardian.email, ...options })
    // Email verification on: sign-up answers without a token (the code is on its way), and signing in before
    // verifying answers 403. Both go to the code screen; the password stays in memory for the sign-in after it.
    if (signup && result.data?.verificationRequired) return onVerify({ email: result.data.email, password, sent: true, ...options })
    if (!signup && result.status === 403) return onVerify({ email: address, password, sent: false, ...options })
    if (signup && result.status === 409) return setError('이미 가입한 이메일이에요. 로그인해 주세요.')
    if (!signup && result.status === 401) return setError('이메일과 비밀번호를 확인해 주세요.')
    if (result.status === 422) return setError('이메일 주소와 비밀번호를 확인해 주세요.')
    setError(problem(result))
  }

  const skip = (
    <button type="button" className="forest-panel-link" onClick={() => onOpen('signup')}>계정 없이 시작하기</button>
  )
  if (start && !accountEnabled) return <p className="forest-start-links">{skip}</p>
  return (
    <>
      {!start && (
        <p className="forest-panel-note">
          {signup ? '이 기기의 학습 기록을 계정에 보관해요.' : '로그인하면 학습 기록을 모아 대시보드로 볼 수 있어요.'}
        </p>
      )}
      {steps && stage === 'child' && <p className="forest-panel-note forest-start-note">캐릭터가 이 이름으로 불러 줄 거예요.</p>}
      <form className={'forest-account-form' + (start ? ' forest-login-start' : '')} noValidate onSubmit={submit}>
        {onboarding && signup && (!steps || stage === 'child') && (
          <Field id={id + '-child'} label="아이 이름" floating={start} error={error} type="text" maxLength={12} value={childName}
            onChange={(event) => { setChildName(event.target.value); setError('') }} />
        )}
        {steps && stage === 'consent' && <SignupConsent value={consent} onChange={(next) => { setConsent(next); setError('') }} />}
        {(!steps || stage === 'account') && (<>
        <Field id={id + '-email'} label={start ? '이메일' : '이메일 주소'} floating={start} error={error} type="email"
          inputMode="email" autoComplete="email"
          autoCapitalize="none" spellCheck="false" maxLength={254} value={email}
          onChange={(event) => { setEmail(event.target.value); setError('') }} />
        <Field id={id + '-password'} label={signup ? '비밀번호 (8자 이상)' : '비밀번호'} floating={start} error={error}
          type="password" autoComplete={signup ? 'new-password' : 'current-password'} maxLength={128} value={password}
          onChange={(event) => { setPassword(event.target.value); setError('') }} />
        {/* 회원가입 1단계: 비밀번호 확인 (다르면 '다음'에서 이 칸 아래 오류 글씨) */}
        {steps && (
          <Field id={id + '-confirm'} label="비밀번호 확인" floating error={error} type="password" autoComplete="new-password"
            maxLength={128} value={confirm} onChange={(event) => { setConfirm(event.target.value); setError('') }} />
        )}
        </>)}
        {/* 실패 문구: 입력칸 바로 아래 작은 글씨 */}
        {error && <p className="forest-field-error" role="alert">{error}</p>}
        {onboarding && !start && (
          <label className="forest-auto-login">
            <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} />
            자동 로그인
          </label>
        )}
        <button type="submit" className="forest-panel-primary"
          disabled={busy || (steps && stage === 'consent' && !requiredAgreed(consent))}>
          {busy ? '확인하고 있어요' : steps ? (stage === 'consent' ? '가입하기' : '다음') : signup ? '가입하기' : '로그인'}{!start && <> <Icon name="next" size={18} /></>}
        </button>
      </form>
      {/* 동의 단계: 문의처는 가입하기 버튼 아래 (동의 내용과 섞이지 않게) */}
      {steps && stage === 'consent' && (
        <p className="forest-consent-contact">{CONSENT_CONTACT.map((line) => <span key={line}>{line}</span>)}</p>
      )}
      {steps && stage !== 'account' ? null : start && signup ? (
        <p className="forest-start-links">
          <button type="button" className="forest-panel-link" onClick={() => onOpen('login')}>이미 계정이 있어요</button>
        </p>
      ) : start ? (
        <p className="forest-start-links">
          <button type="button" className="forest-panel-link" onClick={() => onOpen('signupAccount')}>회원가입</button>
          <span aria-hidden="true">·</span>
          {skip}
        </p>
      ) : (<>
      <button type="button" className="forest-panel-link" onClick={() => onOpen(signup ? 'login' : 'signupAccount')}>
        {signup ? '이미 계정이 있어요' : '계정 만들기'}
      </button>
      {!signup && (
        <button type="button" className="forest-panel-link" onClick={() => onOpen('forgotPassword')}>
          비밀번호를 잊었어요
        </button>
      )}
      </>)}
    </>
  )
}

// --- 비밀번호 재설정: 이메일로 코드 받기 → 코드와 새 비밀번호 입력 → 로그인으로 ---
// The server sends a code by mail (POST /auth/forgot-password, the same answer whether or not the email has an
// account), then checks it with the new password (POST /auth/reset-password).
export function GuardianResetPassword({ initialEmail, onOpen }) {
  const [step, setStep] = useState('email')
  const [email, setEmail] = useState(initialEmail || '')
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [expired, setExpired] = useState(false)
  const [busy, setBusy] = useState(false)
  const id = useId()
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])

  async function send(event) {
    event?.preventDefault()
    if (busy) return
    const address = email.trim()
    if (!EMAIL.test(address)) return setError('이메일 주소를 확인해 주세요.')
    setBusy(true)
    const result = await api.forgotPassword(address)
    if (!alive.current) return
    setBusy(false)
    if (result.data) {
      setCode('')
      setError('')
      setExpired(false)
      return setStep('code')
    }
    if (result.status === 503) return setError(NO_MAIL)
    if (result.status === 429) return setError(TOO_MANY)
    if (result.status === 422) return setError('이메일 주소를 확인해 주세요.')
    setError(problem(result))
  }

  async function reset(event) {
    event.preventDefault()
    if (busy) return
    if (!CODE.test(code)) return setError('메일로 받은 6자리 숫자를 입력해 주세요.')
    if (password.length < 8) return setError('새 비밀번호를 8자 이상 입력해 주세요.')
    setBusy(true)
    const result = await api.resetPassword(email.trim(), code, password)
    if (!alive.current) return
    setBusy(false)
    if (result.data) {
      setPassword('')
      return setStep('done')
    }
    if (result.status === 400) {
      const why = codeProblem(result)
      setExpired(why === 'expired')
      return setError(why === 'expired' ? EXPIRED : '코드가 맞지 않아요. 메일의 6자리 숫자를 확인해 주세요.')
    }
    if (result.status === 429) return setError(TOO_MANY)
    if (result.status === 422) return setError('재설정 코드와 새 비밀번호를 확인해 주세요.')
    setError(problem(result))
  }

  if (step === 'done') {
    return (
      <>
        <p className="forest-panel-note" role="status">비밀번호를 바꿨어요. 새 비밀번호로 로그인해 주세요.</p>
        <button type="button" className="forest-panel-primary" onClick={() => onOpen('login')}>
          로그인하기 <Icon name="next" size={18} />
        </button>
      </>
    )
  }
  if (step === 'code') {
    return (
      <>
        <p className="forest-panel-note" role="status">
          {email.trim()}(으)로 6자리 재설정 코드를 보냈어요. 코드는 15분 동안 쓸 수 있어요.
        </p>
        <form className="forest-account-form" noValidate onSubmit={reset}>
          <CodeField id={id + '-code'} label="재설정 코드 (6자리 숫자)" error={error} value={code}
            onChange={(value) => { setCode(value); setError('') }} />
          <Field id={id + '-password'} label="새 비밀번호 (8자 이상)" error={error} type="password"
            autoComplete="new-password" maxLength={128} value={password}
            onChange={(event) => { setPassword(event.target.value); setError('') }} />
          {error && <p className="forest-field-error" role="alert">{error}</p>}
          <button type="submit" className="forest-panel-primary" disabled={busy}>
            {busy ? '확인하고 있어요' : '비밀번호 바꾸기'} <Icon name="next" size={18} />
          </button>
        </form>
        {/* Expired or used up (5 wrong tries): a new code is the way on, so it is a button, not a link. */}
        <button type="button" className={expired ? 'forest-panel-secondary forest-code-again' : 'forest-panel-link'}
          disabled={busy} onClick={() => send()}>
          코드 다시 받기
        </button>
      </>
    )
  }
  return (
    <>
      <p className="forest-panel-note">가입한 이메일로 비밀번호 재설정 코드를 보내 드려요.</p>
      <form className="forest-account-form" noValidate onSubmit={send}>
        <Field id={id + '-email'} label="이메일 주소" error={error} type="email" inputMode="email" autoComplete="email"
          autoCapitalize="none" spellCheck="false" maxLength={254} value={email}
          onChange={(event) => { setEmail(event.target.value); setError('') }} />
        {error && <p className="forest-field-error" role="alert">{error}</p>}
        <button type="submit" className="forest-panel-primary" disabled={busy}>
          {busy ? '보내고 있어요' : '재설정 코드 받기'} <Icon name="next" size={18} />
        </button>
      </form>
    </>
  )
}

// --- 이메일 인증: 메일로 받은 6자리 코드 → 인증 → 바로 로그인 ---
// account: { email, password, sent } kept in memory only (App.jsx), dropped when this screen closes.
// sent: a code was just mailed (sign-up), so 메일 다시 받기 waits 60 seconds like after a press.
const RESEND_WAIT = 60
export function GuardianVerifyEmail({ account, onSignedIn, onOpen }) {
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [expired, setExpired] = useState(false)
  const [busy, setBusy] = useState(false)
  // 메일 다시 받기 opens again at this time (counted from the clock, so a sleeping tab cannot stretch it).
  const [until, setUntil] = useState(() => (account?.sent ? Date.now() + RESEND_WAIT * 1000 : 0))
  const [, tick] = useState(0)
  const wait = Math.max(0, Math.ceil((until - Date.now()) / 1000))
  const id = useId()
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])
  useEffect(() => {
    if (!until) return undefined
    const timer = setInterval(() => {
      tick((n) => n + 1)
      if (Date.now() >= until) {
        clearInterval(timer)
        setUntil(0)
      }
    }, 1000)
    return () => clearInterval(timer)
  }, [until])

  if (!account) {
    return (
      <>
        <p className="forest-panel-note">다시 로그인하면 인증 코드를 넣을 수 있어요.</p>
        <button type="button" className="forest-panel-primary" onClick={() => onOpen('login')}>
          로그인하기 <Icon name="next" size={18} />
        </button>
      </>
    )
  }

  async function signIn() {
    const result = await api.login(account.email, account.password)
    if (!alive.current) return
    setBusy(false)
    if (result.data?.token) return onSignedIn({
      token: result.data.token, email: result.data.guardian.email,
      remember: account.remember, childName: account.childName, consent: account.consent,
    })
    setError(problem(result))
  }

  async function verify(event) {
    event.preventDefault()
    if (busy) return
    if (!CODE.test(code)) return setError('메일로 받은 6자리 숫자를 입력해 주세요.')
    setBusy(true)
    const result = await api.verifyEmail(account.email, account.password, code)
    if (!alive.current) return
    if (result.data) return signIn()
    setBusy(false)
    if (result.status === 400) {
      const why = codeProblem(result)
      setExpired(why === 'expired')
      return setError(why === 'expired' ? EXPIRED : '코드가 맞지 않아요. 메일의 6자리 숫자를 확인해 주세요.')
    }
    if (result.status === 401) return setError('이메일과 비밀번호를 다시 확인해 주세요. 로그인 화면에서 다시 해 주세요.')
    setError(problem(result))
  }

  async function resend() {
    if (busy || wait > 0) return
    setBusy(true)
    setUntil(Date.now() + RESEND_WAIT * 1000)
    const result = await api.resendVerification(account.email, account.password)
    if (!alive.current) return
    setBusy(false)
    if (result.data) {
      setCode('')
      setError('')
      setExpired(false)
      return setNote('메일을 다시 보냈어요.')
    }
    if (result.status === 409) return signIn() // already verified on another device
    setNote('')
    if (result.status === 429) return setError('메일은 1분에 한 번 받을 수 있어요. 잠시 뒤 다시 눌러 주세요.')
    if (result.status === 503) return setError(NO_MAIL)
    setError(problem(result))
  }

  return (
    <>
      <p className="forest-panel-note">{account.email}로 보낸 6자리 코드를 입력해 주세요.</p>
      <form className="forest-account-form" noValidate onSubmit={verify}>
        <CodeField id={id + '-code'} label="인증 코드 (6자리 숫자)" error={error} value={code}
          onChange={(value) => { setCode(value); setError('') }} />
        {error && <p className="forest-field-error" role="alert">{error}</p>}
        {note && !error && <p className="forest-panel-note forest-code-note" role="status">{note}</p>}
        <button type="submit" className="forest-panel-primary" disabled={busy}>
          {busy ? '확인하고 있어요' : '인증하기'} <Icon name="next" size={18} />
        </button>
      </form>
      <button type="button" className={(expired ? 'forest-panel-secondary forest-code-again' : 'forest-panel-link') + ' forest-resend'}
        disabled={busy || wait > 0} onClick={resend}>
        {wait > 0 ? `메일 다시 받기 (${wait}초)` : '메일 다시 받기'}
      </button>
    </>
  )
}

// --- 보호자 개인정보 동의 (PRIVACY_CONSENT_REQUIRED) ---
// The items come from GET /auth/consent: the server has one consent (one document version), so one required
// item. The server sends no document text yet, so 자세히 보기 shows the version only.
export function GuardianConsent({ guardian, onAccepted, onExpired }) {
  const [agreed, setAgreed] = useState(false)
  const [open, setOpen] = useState(false)
  const [version, setVersion] = useState(guardian.consent?.version || '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const id = useId()
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])

  async function accept() {
    if (busy || !agreed) return
    setBusy(true)
    const result = await api.acceptConsent(guardian.token, version)
    if (!alive.current) return
    setBusy(false)
    if (result.data?.accepted) return onAccepted(result.data)
    if (result.status === 401) return onExpired()
    if (result.status === 409) {
      // The document changed while this screen was open: show the new one and ask again.
      const latest = await api.consent(guardian.token)
      if (!alive.current) return
      if (latest.data?.version) setVersion(latest.data.version)
      setAgreed(false)
      return setError('동의 문서가 바뀌었어요. 바뀐 내용을 확인하고 다시 동의해 주세요.')
    }
    setError(problem(result))
  }

  return (
    <>
      <p className="forest-panel-note">아이의 학습 기록을 저장하려면 보호자 동의가 필요해요.</p>
      <div className="forest-consent-item">
        <label className="forest-consent-check" htmlFor={id + '-general'}>
          <input id={id + '-general'} type="checkbox" checked={agreed} required
            onChange={(event) => { setAgreed(event.target.checked); setError('') }} />
          <span><strong>[필수]</strong> 개인정보 수집·이용 동의</span>
        </label>
        <button type="button" className="forest-panel-link forest-consent-more" aria-expanded={open}
          aria-controls={id + '-detail'} onClick={() => setOpen(!open)}>
          자세히 보기
        </button>
        {open && (
          <div className="forest-consent-detail" id={id + '-detail'}>
            <p>동의 문서 버전 {version}</p>
          </div>
        )}
      </div>
      {error && <p className="forest-field-error" role="alert">{error}</p>}
      <button type="button" className="forest-panel-primary forest-consent-start" disabled={!agreed || busy} onClick={accept}>
        {busy ? '저장하고 있어요' : '동의하고 시작'} <Icon name="next" size={18} />
      </button>
    </>
  )
}

// --- 보호자 계정 (로그인 후): 이메일, 아이 별명, 로그아웃, 계정과 기록 삭제 ---
export function GuardianAccountInfo({ guardian, linkNote, onSignOut, onOpen }) {
  return (
    <>
      {linkNote && <p className="forest-panel-note" role="status">{linkNote}</p>}
      <p className="report-recipient">
        이메일 <strong>{guardian.email}</strong>
      </p>
      <p className="report-recipient">
        숲 친구 이름 <strong>{guardian.profileName || '불러오고 있어요'}</strong>
      </p>
      <button type="button" className="forest-panel-secondary" onClick={onSignOut}>로그아웃</button>
      <div className="forest-account-delete">
        <button type="button" className="forest-panel-link" onClick={() => onOpen('deleteAccount')}>계정과 기록 삭제</button>
      </div>
    </>
  )
}

// --- 계정과 기록 삭제: 비밀번호를 다시 받는 확인 단계 한 번 ---
// After it works the account is gone (App.jsx forgets it and makes a new device id); this panel shows the result.
export function GuardianDeleteAccount({ guardian, onOpen, onDeleted, onExpired }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const id = useId()
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (!password) return setError('비밀번호를 입력해 주세요.')
    setBusy(true)
    const result = await api.deleteAccount(guardian.token, password)
    if (!alive.current) return
    setBusy(false)
    if (result.data) {
      setDone(true)
      return onDeleted()
    }
    if (result.status === 401) return onExpired()
    if (result.status === 403) return setError('비밀번호를 확인해 주세요.')
    setError(problem(result))
  }

  if (done) {
    return (
      <>
        <p className="forest-panel-note" role="status">계정과 학습 기록을 지웠어요.</p>
        <button type="button" className="forest-panel-secondary" onClick={() => onOpen('guardian')}>설정으로 돌아가기</button>
      </>
    )
  }
  return (
    <>
      <p className="forest-panel-note">보호자 계정과 아이의 학습 기록을 모두 지워요. 지운 기록은 되돌릴 수 없어요.</p>
      <form className="forest-account-form" noValidate onSubmit={submit}>
        <Field id={id + '-password'} label="비밀번호" error={error} type="password" autoComplete="current-password"
          maxLength={128} value={password} onChange={(event) => { setPassword(event.target.value); setError('') }} />
        {error && <p className="forest-field-error" role="alert">{error}</p>}
        <button type="submit" className="forest-panel-primary" disabled={busy}>
          {busy ? '지우고 있어요' : '삭제하기'}
        </button>
      </form>
      <button type="button" className="forest-panel-link" onClick={() => onOpen('guardianAccount')}>취소</button>
    </>
  )
}

// --- 학습 대시보드 ---
// One column, three questions: how much (walks + sticker dots), which feeling is hard, did they talk.
function Bar({ ratio }) {
  return (
    <span className="dashboard-bar" aria-hidden="true">
      <span style={{ width: barWidth(ratio) + '%' }} />
    </span>
  )
}

// Two-part period switch in the panel title row (next to close). Shaped unlike the number line:
// a pill with a check and border on the selected part, 48px tall for touch.
export function PeriodToggle({ kind, onChange }) {
  return (
    <div className="dashboard-toggle" role="group" aria-label="기간">
      {PERIODS.map((period) => (
        <button key={period.kind} type="button" aria-pressed={kind === period.kind} onClick={() => onChange(period.kind)}>
          {kind === period.kind && <span aria-hidden="true">✓</span>}
          {period.label}
        </button>
      ))}
    </div>
  )
}

// Panels.jsx renders this with key={kind}, so switching 주간/월간 starts again from this week/month.
export function GuardianDashboard({ guardian, onOpen, onExpired, onEnsureChild, media = null, kind = 'week' }) {
  const [offset, setOffset] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState({ loading: true, report: null })
  const ready = Boolean(guardian.token && guardian.profileId)
  const period = periodFor(kind, offset)
  useEffect(() => {
    if (!ready) return undefined
    let alive = true
    setState({ loading: true, report: null, months: null })
    const shown = periodFor(kind, offset)
    // 월간 also loads walks per month for the last six months; if that fails the totals use the report
    // and the chart is hidden.
    const monthly = kind === 'month'
      ? api.monthly(guardian.token, guardian.profileId, { to: monthKey(shown), months: 6 })
      : Promise.resolve(null)
    Promise.all([api.report(guardian.token, guardian.profileId, shown), monthly]).then(([result, perMonth]) => {
      if (!alive) return
      if (result.status === 401) return onExpired()
      setState({ loading: false, report: result.data, months: perMonth?.data?.months ?? null })
    })
    return () => { alive = false }
  }, [ready, guardian.token, guardian.profileId, kind, offset, attempt, onExpired])

  if (!guardian.token) {
    return (
      <>
        <p className="forest-panel-note">로그인하면 볼 수 있어요.</p>
        <button type="button" className="forest-panel-primary" onClick={() => onOpen('login')}>
          로그인하기 <Icon name="next" size={18} />
        </button>
      </>
    )
  }
  if (!guardian.profileId && needsConsent(guardian)) {
    return (
      <>
        <p className="forest-panel-note">개인정보 동의를 마치면 볼 수 있어요.</p>
        <button type="button" className="forest-panel-primary" onClick={() => onOpen('consent')}>
          동의하러 가기 <Icon name="next" size={18} />
        </button>
      </>
    )
  }
  if (!guardian.profileId) {
    return (
      <>
        <p className="forest-panel-note">지금은 아이 정보를 불러올 수 없어요.</p>
        <button type="button" className="forest-panel-secondary" onClick={onEnsureChild}>다시 불러오기</button>
      </>
    )
  }

  const r = state.report
  return (
    <div className="dashboard">
      <div className="dashboard-nav">
        <button type="button" aria-label={kind === 'month' ? '이전 달' : '이전 주'} onClick={() => setOffset(offset - 1)}>
          <span className="dashboard-prev"><Icon name="next" size={20} /></span>
        </button>
        <span aria-live="polite">{period.name}</span>
        <button type="button" aria-label={kind === 'month' ? '다음 달' : '다음 주'} disabled={period.current}
          onClick={() => setOffset(offset + 1)}>
          <Icon name="next" size={20} />
        </button>
      </div>
      {state.loading && <p className="forest-panel-note" role="status">불러오고 있어요.</p>}
      {!state.loading && !r && (
        <>
          <p className="forest-panel-note" role="alert">지금은 기록을 불러올 수 없어요.</p>
          <button type="button" className="forest-panel-secondary" onClick={() => setAttempt(attempt + 1)}>다시 불러오기</button>
        </>
      )}
      {r && !hasRecords(r) && <p className="forest-panel-note">이 기간에는 기록이 없어요.</p>}
      {r && hasRecords(r) && <DashboardParts period={period} report={r} months={state.months} />}
      {/* Consent required and the camera or microphone off for this child: their records are not saved.
          Names only what is off; hidden when both are on. */}
      {guardian.consent?.required && mediaOffLine(media) && (
        <p className="dashboard-detail dashboard-media">{mediaOffLine(media)}</p>
      )}
    </div>
  )
}

function DashboardParts({ period, report: r, months }) {
  const [before, count, after] = walkLine(period, r)
  const practice = practiceEmotion(r.emotion)
  const story = storyLine(r.story)
  return (
    <>
      {period.kind === 'week' ? (
        <section className="dashboard-section" aria-label="얼마나 했나">
          <p className="dashboard-line">{before} <strong>{count}</strong> {after}</p>
          {replayLine(r) && <p className="dashboard-detail">{replayLine(r)}</p>}
          <StickerDots days={stickerDots(r.fromDay, r.toDay, r.stickerDays)} />
        </section>
      ) : (
        // 월간: this month and last month beside a small calendar, then walks per month for six months.
        <section className="dashboard-section" aria-label="얼마나 했나">
          <div className="dashboard-month">
            <dl className="dashboard-stats">
              {monthTotals(period, months, r).map(([name, value]) => (
                <div key={name}><dt>{name}</dt><dd>{value}</dd></div>
              ))}
            </dl>
            <MonthCalendar calendar={monthCalendar(period, r.stickerDays)} />
          </div>
          {replayLine(r) && <p className="dashboard-detail">{replayLine(r)}</p>}
          {months?.length > 1 && <MonthChart months={months} />}
        </section>
      )}
      <section className="dashboard-section" aria-labelledby="dash-emotion">
        <h3 id="dash-emotion">감정별 정답률</h3>
        <ul className="dashboard-rows">
          {emotionRows(r.emotion).map((row) => (
            <li key={row.topicId}>
              <span className="dashboard-label">{row.label}</span>
              {row.percent === null
                ? <span className="dashboard-empty">기록 없음</span>
                : <><Bar ratio={row.ratio} /><strong className="dashboard-value"
                  aria-label={`${row.answers}번 중 ${row.correct}번 맞힘`}>{row.value}</strong></>}
            </li>
          ))}
        </ul>
        {practice && <p className="dashboard-detail">더 연습해 볼 감정: {practice}</p>}
      </section>
      <section className="dashboard-section" aria-labelledby="dash-story">
        <h3 id="dash-story">동화 대화</h3>
        <p className="dashboard-line">
          <strong>{story.count}</strong> 이야기했어요<span className="dashboard-dot" aria-hidden="true">·</span>말로 답한 비율 <strong>{story.voice}</strong>
        </p>
      </section>
    </>
  )
}

// 주간: seven fixed-size circles, centred as a group, each with its weekday below (green with a leaf on sticker days).
function StickerDots({ days }) {
  return (
    <ol className="dashboard-week" aria-label="스티커 받은 날">
      {days.map((day) => (
        <li key={day.date} aria-label={day.name + (day.got ? ' 스티커 받음' : '')}>
          <span className={day.got ? 'dashboard-circle got' : 'dashboard-circle'} aria-hidden="true">
            {day.got && <Icon name="leaf" size={20} />}
          </span>
          <span className="dashboard-weekday" aria-hidden="true">{day.weekday}</span>
        </li>
      ))}
    </ol>
  )
}

// 월간: the 주간 circles grown into a Monday-first calendar, weekdays once on top.
// Date number inside each circle: green with a white number on walked days, a faint number otherwise,
// a thin green ring on today. Days outside the month stay empty.
function MonthCalendar({ calendar }) {
  return (
    <ol className="dashboard-calendar" aria-label="산책한 날">
      {calendar.weekdays.map((day) => <li key={day} className="dashboard-weekday" aria-hidden="true">{day}</li>)}
      {calendar.cells.map((cell, i) => (cell === null
        ? <li key={'b' + i} aria-hidden="true" />
        : (
          <li key={cell.date} aria-label={cell.name + (cell.walked ? ' 산책함' : '') + (cell.today ? ' 오늘' : '')}>
            <span aria-hidden="true"
              className={['dashboard-circle', cell.walked ? 'got' : 'is-zero', cell.today && 'is-today'].filter(Boolean).join(' ')}>
              {cell.day}
            </span>
          </li>
        )))}
    </ol>
  )
}

// 월간: walks per month for six months as a small line chart, no library. The viewed month is the
// rightmost point and the only solid one; numbers above the points, month names below.
function MonthChart({ months }) {
  const chart = monthChart(months)
  return (
    <svg className="dashboard-chart" viewBox={`0 0 ${chart.width} ${chart.height}`} role="img"
      aria-label={'월별 산책 수: ' + chart.points.map((p) => `${p.label} ${p.value}번`).join(', ')}>
      <polyline points={chart.line} />
      {chart.points.map((p) => (
        <g key={p.label} className={p.current ? 'is-current' : undefined}>
          <circle cx={p.x} cy={p.y} r={p.current ? 5 : 4} />
          <text x={p.x} y={p.y - 8} textAnchor="middle">{p.value}</text>
          <text x={p.x} y={chart.height - 2} textAnchor="middle" className="dashboard-chart-month">{p.label}</text>
        </g>
      ))}
    </svg>
  )
}
