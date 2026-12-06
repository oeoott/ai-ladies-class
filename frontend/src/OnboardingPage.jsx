import { useId, useLayoutEffect, useRef } from 'react'
import { ArrowLeft, BookOpen, Sprout } from 'lucide-react'
import './onboarding-page.css'

const art = import.meta.env.BASE_URL + 'art/'

const guide = {
  firstVisit: [1, '안녕! 나는 라온이야.', '함께 숲속 모험을 떠나볼까?'],
  signupAccount: [2, '새로운 친구가 생겨서 기뻐!', '친구의 이름을 알려줄래?'],
  signup: [2, '새로운 친구가 생겨서 기뻐!', '보호자님과 함께 준비해 볼까?'],
  gate: [3, '안전한 모험을 위해', '보호자님만의 비밀번호를 만들어요!'],
  login: [2, '다시 만나서 반가워!', '우리 함께 모험을 이어가 볼까?'],
  forgotPassword: [2, '잠깐 쉬어 가도 괜찮아!', '보호자님과 함께 준비해 볼까?'],
  verifyEmail: [2, '모험 준비가 거의 끝났어!', '보호자님과 이메일을 확인해요.'],
  consent: [3, '안전한 숲속 모험을 위해', '보호자님과 함께 확인해요.'],
}

export function isOnboardingPage(mode) {
  return Object.hasOwn(guide, mode)
}

export function OnboardingPage({ mode, title, onBack, children }) {
  const [step, greeting, prompt] = guide[mode]
  const titleId = useId()
  const heading = useRef(null)

  useLayoutEffect(() => {
    window.scrollTo(0, 0)
    heading.current?.focus({ preventScroll: true })
  }, [mode])

  return (
    <OnboardingFrame titleId={titleId} onBack={onBack} progress={step + ' / 3'} progressLabel={`총 3단계 중 ${step}단계`}>
      <div className="onboarding-split">
        <OnboardingGuide greeting={greeting} prompt={prompt} />
        <section className={'forest-panel onboarding-content is-' + mode}>
          <h1 ref={heading} id={titleId} tabIndex="-1">{title}</h1>
          {children}
        </section>
      </div>
    </OnboardingFrame>
  )
}

export function OnboardingFrame({ titleId, onBack, progress, progressLabel, className = '', showBrand = true, children }) {
  return (
    <main id="main-content" className={`onboarding-page ${className}`.trim()} aria-labelledby={titleId}>
      <img className="onboarding-landscape" src={art + 'onboarding-garden.png'} alt="" />
      <header className="onboarding-header">
        {onBack && (
          <button type="button" className="onboarding-back" onClick={onBack}>
            <ArrowLeft size={21} aria-hidden="true" /> 뒤로 가기
          </button>
        )}
        {showBrand && <div className="onboarding-brand">
          <img src={art + 'doodle-title-frame.png'} alt="" />
          <span>두들</span>
        </div>}
        {progress && <span className="onboarding-progress" aria-label={progressLabel}>{progress}</span>}
      </header>
      {children}
    </main>
  )
}

export function OnboardingGuide({ greeting, prompt }) {
  return (
    <div className="onboarding-guide">
      <p className="onboarding-bubble">{greeting}<br />{prompt}</p>
      <img src={art + 'lion.webp'} width={590} height={724} alt="숲 친구 라온이" />
    </div>
  )
}

export function OnboardingChoices({ accountEnabled, onOpen }) {
  const id = useId()
  return (
    <>
      <p className="onboarding-description">우리 함께 새로운 모험을 시작해요.</p>
      <div className="onboarding-choices" role="group" aria-label="계정 선택">
        <button type="button" className="onboarding-choice" aria-labelledby={id + '-new'} aria-describedby={id + '-new-details'}
          onClick={() => onOpen(accountEnabled ? 'signupAccount' : 'signup')}>
          <Sprout size={30} aria-hidden="true" />
          <span><strong id={id + '-new'}>처음이에요</strong><span id={id + '-new-details'}>새로운 모험 시작하기</span></span>
        </button>
        {accountEnabled && (
          <button type="button" className="onboarding-choice onboarding-choice-returning"
            aria-labelledby={id + '-returning'} aria-describedby={id + '-returning-details'} onClick={() => onOpen('login')}>
            <BookOpen size={30} aria-hidden="true" />
            <span><strong id={id + '-returning'}>이미 가입했어요</strong><span id={id + '-returning-details'}>이어서 모험하기</span></span>
          </button>
        )}
      </div>
    </>
  )
}
