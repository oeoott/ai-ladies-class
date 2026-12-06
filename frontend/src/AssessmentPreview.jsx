import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, CalendarDays, Check, ClipboardList, Clock3, Leaf } from 'lucide-react'
import { OnboardingFrame, OnboardingGuide } from './OnboardingPage.jsx'
import { LearningAdventure } from './LearningAdventure.jsx'
import './learning-precheck.css'
import './assessment-preview.css'

const areas = ['기본 학습 특성', '감정 탐색', '표정 거울', '동화 놀이']
const preparationMs = 2000
const readingOptions = ['아직 한글을 읽기 어려워요.', '간단한 단어를 읽을 수 있어요.', '문장을 읽을 수 있어요.']
const questionPairs = [
  ['기쁨, 슬픔과 같은 기본적인 감정을 그림이나 사진에서 찾아낼 수 있다.', '화남, 놀람, 무서움 등 다양한 감정을 구별할 수 있다.'],
  ['서로 다른 사람이 비슷한 감정을 표현한 사진을 보고 같은 감정으로 연결할 수 있다.', '같은 감정이라도 약하게 또는 강하게 표현되는 차이를 구별할 수 있다.'],
  ['입 벌리기, 볼 부풀리기 등 간단한 얼굴 움직임을 따라 할 수 있다.', '웃는 표정이나 놀란 표정 등 간단한 표정을 모방할 수 있다.'],
  ['거울이나 화면을 보며 자신이 만든 표정을 스스로 조절해 볼 수 있다.', '시범 없이 감정의 이름이나 그림만 제시해도 해당 감정을 나타내는 표정을 만들어 볼 수 있다.'],
  ['짧고 간단한 문장으로 설명된 상황을 이해할 수 있다.', '선물을 받거나 장난감을 잃어버리는 등 익숙한 상황에서 등장인물이 느낄 수 있는 감정을 추측할 수 있다.'],
  ['등장인물이 특정 감정을 느끼는 이유를 이해하고 선택하거나 설명할 수 있다.', '같은 상황에서도 등장인물마다 서로 다른 감정을 느낄 수 있음을 이해한다.'],
]
const expressionOptions = ['몸짓이나 그림 등으로 표현해요.', '주로 단어로 표현해요.', '간단한 문장으로 표현해요.', '긴 문장으로 표현할 수 있어요.']
const resultCards = [
  ['감정 탐색', 'emotions'],
  ['표정 거울', 'mirror'],
  ['동화 놀이', 'story'],
]
const responseScale = [
  [1, '수행 어려움'],
  [2, '많은 도움'],
  [3, '간단한 도움'],
  [4, '거의 혼자'],
  [5, '혼자서 가능'],
]

function AssessmentProgress({ current }) {
  return (
    <ol className="assessment-progress" aria-label="평가 영역">
      {areas.map((area, index) => (
        <li key={area} aria-label={area} aria-current={index === current ? 'step' : undefined}
          className={index < current ? 'is-complete' : undefined}>
          <span className="assessment-progress-bar" />
        </li>
      ))}
    </ol>
  )
}

function AssessmentIntro({ child, titleProps, onStart }) {
  return (
    <>
      <div className="onboarding-split assessment-intro">
        <OnboardingGuide greeting="안녕! 모험을 시작하기 전에" prompt="친구에 대해 조금 더 알고 싶어!" />
        <section className="forest-panel onboarding-content">
          <div className="assessment-paper assessment-intro-copy">
            <h1 {...titleProps}>학습을 시작하기 전에<br />{child}에 대해 알려주세요!</h1>
            <p className="onboarding-description">{child}에게 꼭 맞는 감정 학습을 준비할 수 있도록 보호자님께 몇 가지 질문을 드릴게요.</p>
            <ul className="assessment-intro-points">
              <li><ClipboardList aria-hidden="true" /> 총 16문항</li>
              <li><Clock3 aria-hidden="true" /> 약 4~6분 소요</li>
              <li><CalendarDays aria-hidden="true" /> 최근 4주간의 행동을 기준으로 응답</li>
            </ul>
          </div>
          <button type="button" className="forest-panel-primary" onClick={onStart}>
            시작하기 <ArrowRight size={22} aria-hidden="true" />
          </button>
        </section>
      </div>
      <p className="assessment-disclaimer">본 평가는 의료적 진단이 아닌, 아동에게 적합한 학습 단계를 준비하기 위한 사전 평가입니다.</p>
    </>
  )
}

function LearningProfileQuestions({ child, reading, setReading, minutes, setMinutes, unknownTime, setUnknownTime }) {
  const id = useId()
  return (
    <div className="assessment-profile-grid">
      <fieldset>
        <legend>1. {child}는 한글을 어느 정도 읽을 수 있나요?</legend>
        <div className="assessment-reading">
          {readingOptions.map((option) => (
            <label key={option}>
              <input type="radio" name={id + '-reading'} checked={reading === option} onChange={() => setReading(option)} />
              <span>{option}</span>
              <Check size={20} aria-hidden="true" />
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>2. {child}가 한 번에 집중할 수 있는 시간은 어느 정도인가요?</legend>
        <p id={id + '-hint'} className="assessment-hint">평소 학습 활동을 기준으로 입력해 주세요.</p>
        <div className="assessment-time">
          <input type="number" inputMode="numeric" min="1" step="1" placeholder="10"
            value={minutes} disabled={unknownTime} aria-label="집중 시간 (분)" aria-describedby={id + '-hint'}
            onChange={(event) => {
              if (/^\d*$/.test(event.target.value)) setMinutes(event.target.value)
            }} />
          <span>분</span>
        </div>
        <label className="assessment-checkbox">
          <input type="checkbox" checked={unknownTime} onChange={(event) => setUnknownTime(event.target.checked)} />
          잘 모르겠어요.
        </label>
      </fieldset>
    </div>
  )
}

function AssessmentQuestion({ number, question, answer, onAnswer }) {
  const id = useId()
  return (
    <fieldset>
      <legend>{number}. {question}</legend>
      <div className="assessment-score-grid">
        {responseScale.map(([score, label]) => (
          <label key={score}>
            <input type="radio" name={id + '-score'} checked={answer === score} onChange={() => onAnswer(score)} />
            <strong>{score}</strong>
            <span>{label}</span>
            <Check size={18} aria-hidden="true" />
          </label>
        ))}
      </div>
      <label className="assessment-checkbox assessment-unobserved">
        <input type="checkbox" checked={answer === 'unobserved'}
          onChange={(event) => onAnswer(event.target.checked ? 'unobserved' : undefined)} />
        관찰한 적이 없어요
      </label>
    </fieldset>
  )
}

export function AssessmentPreview({ childName, onComplete }) {
  const [page, setPage] = useState(0)
  const [reading, setReading] = useState('')
  const [minutes, setMinutes] = useState('')
  const [unknownTime, setUnknownTime] = useState(false)
  const [answers, setAnswers] = useState({})
  const [expression, setExpression] = useState('')
  const [discomfort, setDiscomfort] = useState('')
  const [none, setNone] = useState(false)
  const [adventure, setAdventure] = useState('choose')
  const titleId = useId()
  const heading = useRef(null)
  const child = childName ? childName + ' 어린이' : '아이'
  const first = page * 2 - 1
  const questions = questionPairs[page - 3]
  const canContinue = page === 1
    ? Boolean(reading && (unknownTime || (/^[1-9]\d*$/.test(minutes) && Number.isSafeInteger(Number(minutes)))))
    : page === 2 ? Boolean(expression && (none || discomfort.trim()))
      : questions?.every((_, index) => answers[first + index] !== undefined)

  useEffect(() => {
    if (page !== 9) return
    const timer = window.setTimeout(() => setPage(10), preparationMs)
    return () => window.clearTimeout(timer)
  }, [page])

  useLayoutEffect(() => {
    window.scrollTo(0, 0)
    heading.current?.focus({ preventScroll: true })
  }, [page])

  function previous() {
    setPage(page - 1)
  }

  const titleProps = { id: titleId, ref: heading, tabIndex: -1 }
  if (page >= 9) {
    const art = import.meta.env.BASE_URL + 'art/'
    return (
      <OnboardingFrame className={'assessment-page ' + (page === 10 ? 'assessment-result-page'
        : page === 11 && adventure === 'choose' ? 'assessment-choose-page' : 'assessment-welcome')}
        titleId={titleId} showBrand={false}>
        <section className={'forest-panel onboarding-content assessment-form assessment-outcome' + (page === 11 ? ' precheck-form' : '')}>
          {page === 9 ? <div className="assessment-paper assessment-preparing" role="status">
            <div className="assessment-preparing-guide">
              <Leaf aria-hidden="true" /><img src={art + 'lion.webp'} alt="" /><Leaf aria-hidden="true" />
            </div>
            <h1 {...titleProps}>{child}에게 꼭 맞는<br />학습을 준비하고 있어요!</h1>
            <p>감정 탐색, 표정 거울, 동화 놀이의 학습 단계를 준비하고 있어요.</p>
            <div className="assessment-preparing-track" aria-hidden="true" style={{ '--preparation-duration': preparationMs + 'ms' }}><span /></div>
            <p>잠시만 기다려 주세요.</p>
          </div> : page === 10 ? <div className="assessment-paper">
            <h1 {...titleProps}>{child}의 모험 준비가 끝났어요!</h1>
            <div className="assessment-results">
              {resultCards.map(([title, image]) => (
                <article key={title}>
                  <header className="assessment-result-heading">
                    <img src={art + `raon-sticker-${image}.png`} alt="" />
                    <span className="assessment-result-divider" aria-hidden="true" />
                    <h2>{title}</h2>
                  </header>
                  <img className="assessment-level" src={art + 'level-2-badge.png'} alt="LEVEL 2" />
                </article>
              ))}
            </div>
            <p className="assessment-result-note">
              {child}의 속도에 맞춰 함께 성장해요.<br />
              학습 단계는 앞으로의 활동에 따라 조정할 수 있어요.
            </p>
            <button type="button" className="forest-panel-primary" onClick={() => { setAdventure('choose'); setPage(11) }}>
              나의 모험 친구 선택하기 <ArrowRight size={22} aria-hidden="true" />
            </button>
          </div> : <div className="assessment-paper precheck-form">
            <LearningAdventure stage={adventure} labelId={titleId}
              onStage={(stage) => stage === 'result' ? setPage(10) : setAdventure(stage)}
              onStart={onComplete ?? (() => window.location.assign(import.meta.env.BASE_URL))} />
          </div>}
        </section>
      </OnboardingFrame>
    )
  }
  return (
    <OnboardingFrame className={'assessment-page' + (page === 0 ? ' assessment-welcome' : '')}
      titleId={titleId} onBack={page > 0 ? previous : undefined} showBrand={false}
      progress={page > 0 ? `${first}–${first + 1} / 16` : undefined}
      progressLabel={`16문항 중 ${first}번부터 ${first + 1}번`}>
      {page === 0 ? <AssessmentIntro child={child} titleProps={titleProps} onStart={() => setPage(1)} /> : (
        <form className="forest-panel onboarding-content assessment-form" noValidate onSubmit={(event) => {
          event.preventDefault()
          if (!canContinue) return
          setPage(page + 1)
        }}>
          <AssessmentProgress current={Math.floor((page - 1) / 2)} />
          <div className="assessment-paper">
            <div className="assessment-section-heading">
              <div>
                <h1 {...titleProps}>{areas[Math.floor((page - 1) / 2)]}</h1>
              </div>
            </div>
            {page === 1 ? <LearningProfileQuestions {...{ child, reading, setReading, minutes, setMinutes, unknownTime, setUnknownTime }} />
              : page === 2 ? <div className="assessment-profile-grid">
                <fieldset>
                  <legend>3. {child}는 자신의 생각을 어떻게 표현하나요?</legend>
                  <div className="assessment-reading">
                    {expressionOptions.map((option) => <label key={option}>
                      <input type="radio" name={titleId + '-expression'} checked={expression === option} onChange={() => setExpression(option)} />
                      <span>{option}</span><Check size={20} aria-hidden="true" />
                    </label>)}
                  </div>
                </fieldset>
                <fieldset>
                  <legend>4. {child}가 불편해하거나 피하고 싶어 하는 것이 있나요?</legend>
                  <p className="assessment-hint">편안하게 학습할 수 있도록 참고할게요.</p>
                  <textarea aria-label="불편해하거나 피하고 싶은 것" placeholder="예: 큰 소리, 특정 동물, 무서운 그림 등"
                    value={discomfort} disabled={none} onChange={(event) => setDiscomfort(event.target.value)} />
                  <label className="assessment-checkbox">
                    <input type="checkbox" checked={none} onChange={(event) => {
                      setNone(event.target.checked)
                      if (event.target.checked) setDiscomfort('')
                    }} />
                    특별히 없어요.
                  </label>
                </fieldset>
              </div> : (
              <div className="assessment-question-stack">
                {questions.map((question, index) => (
                  <AssessmentQuestion key={question} number={first + index} question={question} answer={answers[first + index]}
                    onAnswer={(answer) => setAnswers((current) => ({ ...current, [first + index]: answer }))} />
                ))}
              </div>
            )}
          </div>
          <footer className={'assessment-navigation' + (page === 8 ? ' assessment-navigation-final' : '')}>
            <button type="button" className="forest-panel-secondary" onClick={previous}>
              <ArrowLeft size={22} aria-hidden="true" /> 이전
            </button>
            <span aria-hidden="true" />
            <button type="submit" className="forest-panel-primary" disabled={!canContinue}>
              {page === 8 ? '평가 완료하기' : '다음'} <ArrowRight size={22} aria-hidden="true" />
            </button>
          </footer>
        </form>
      )}
    </OnboardingFrame>
  )
}
