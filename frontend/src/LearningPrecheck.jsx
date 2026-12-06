import { useId, useLayoutEffect, useRef, useState } from 'react'
import {
  ArrowLeft, ArrowRight, BookOpen, Check, Clock3, Hand, MessageCircle, MessagesSquare, Type,
} from 'lucide-react'
import { LearningAdventure } from './LearningAdventure.jsx'
import './learning-precheck.css'

const readingOptions = [
  { icon: BookOpen, text: '한글을 읽지 못해요.' },
  { icon: Type, text: '간단한 단어를 읽을 수 있어요.' },
  { icon: BookOpen, text: '문장을 읽고 이해할 수 있어요.' },
]
const expressionOptions = [
  { icon: Hand, text: '말로 표현하기 어려워요.' },
  { icon: Type, text: '단어 단위로 표현할 수 있어요.' },
  { icon: MessageCircle, text: '간단한 문장으로 표현할 수 있어요.' },
  { icon: MessagesSquare, text: '길고 복잡한 문장으로 표현할 수 있어요.' },
]
const introFriends = ['lion', 'rabbit', 'bear']
const presets = ['5', '10', '15', '20']
const basicQuestions = [
  { title: '아동의 한글 읽기 능력은 어느 정도인가요?' },
  { title: '아동이 한 가지 활동에 연속으로 집중할 수 있는 시간은 어느 정도인가요?' },
  { title: '아동의 문장 구사 능력은 어느 정도인가요?' },
  { title: '아동이 싫어하거나 불편해하는 물건, 단어, 소리 또는 상황이 있나요?' },
]
const areas = [
  {
    name: '감정 탐색',
    items: [
      '기쁨, 슬픔과 같은 기본적인 감정을 그림이나 사진에서 찾아낼 수 있다.',
      '화남, 놀람, 무서움 등 다양한 감정을 구별할 수 있다.',
      '서로 다른 사람이 비슷한 감정을 표현한 사진을 보고 같은 감정으로 연결할 수 있다.',
      '같은 감정이라도 약하게 또는 강하게 표현되는 차이를 구별할 수 있다.',
    ],
  },
  {
    name: '표정 거울',
    items: [
      '입 벌리기, 볼 부풀리기 등 간단한 얼굴 움직임을 따라 할 수 있다.',
      '웃는 표정이나 놀란 표정 등 간단한 표정을 모방할 수 있다.',
      '거울이나 화면을 보며 자신이 만든 표정을 스스로 조절해 볼 수 있다.',
      '시범 없이 감정의 이름이나 그림만 제시해도 해당 감정을 나타내는 표정을 만들어 볼 수 있다.',
    ],
  },
  {
    name: '동화 놀이',
    items: [
      '짧고 간단한 문장으로 설명된 상황을 이해할 수 있다.',
      '선물을 받거나 장난감을 잃어버리는 등 익숙한 상황에서 등장인물이 느낄 수 있는 감정을 추측할 수 있다.',
      '등장인물이 특정 감정을 느끼는 이유를 이해하고 선택하거나 설명할 수 있다.',
      '같은 상황에서도 등장인물마다 서로 다른 감정을 느낄 수 있음을 이해한다.',
    ],
  },
]
const ratings = [
  { value: 1, label: '1점', detail: '충분한 도움을 받아도 수행하기 어려워요.' },
  { value: 2, label: '2점', detail: '반복적인 설명이나 시범을 받으면 할 수 있어요.' },
  { value: 3, label: '3점', detail: '간단한 힌트나 설명을 받으면 할 수 있어요.' },
  { value: 4, label: '4점', detail: '대부분 스스로 할 수 있지만 가끔 도움이 필요해요.' },
  { value: 5, label: '5점', detail: '도움 없이 스스로 일관되게 할 수 있어요.' },
  { value: 'unknown', label: '미확인', detail: '관찰한 경험이 없거나 판단하기 어려워요.' },
]
const ratedQuestions = areas.flatMap(({ name, items }) => items.map((title) => ({ title, area: name })))
const questions = [...basicQuestions, ...ratedQuestions]
const questionCount = questions.length

function areaResults(answers) {
  let offset = 0
  return areas.map(({ name, items }) => {
    const scores = items.map((_, index) => answers[offset + index])
    offset += items.length
    if (!scores.every(Number.isInteger)) return { name, level: null }
    const total = scores.reduce((sum, score) => sum + score, 0)
    return { name, total, level: total < 10 ? 1 : total < 16 ? 2 : 3 }
  })
}

function RadioCards({ name, options, value, onChange }) {
  return (
    <div className="precheck-options">
      {options.map(({ icon: Icon, text }) => (
        <label key={text} className="precheck-choice">
          <input type="radio" name={name} value={text} checked={value === text}
            onChange={() => onChange(text)} />
          <span className="precheck-choice-icon"><Icon size={20} aria-hidden="true" /></span>
          <span>{text}</span>
          <span className="precheck-choice-state" aria-hidden="true"><Check size={14} /></span>
        </label>
      ))}
    </div>
  )
}

export function LearningPrecheck({ background, onComplete }) {
  const [step, setStep] = useState(0)
  const [adventure, setAdventure] = useState(null)
  const [reading, setReading] = useState('')
  const [focusTime, setFocusTime] = useState('')
  const [unknownTime, setUnknownTime] = useState(false)
  const [expression, setExpression] = useState('')
  const [discomfort, setDiscomfort] = useState('')
  const [none, setNone] = useState(false)
  const [scores, setScores] = useState({})
  const dialog = useRef(null)
  const heading = useRef(null)
  const answer = useRef(null)
  const scoreGuide = useRef(null)
  const id = useId()
  const question = questions[step - 1]
  const ratingIndex = step - basicQuestions.length - 1
  const rating = ratingIndex >= 0
  const validTime = /^[1-9]\d*$/.test(focusTime) && Number.isSafeInteger(Number(focusTime))
  const canContinue = rating ? scores[ratingIndex] !== undefined : [true, reading, unknownTime || validTime, expression, none || discomfort.trim()][step]

  useLayoutEffect(() => {
    const element = dialog.current
    const previousFocus = document.activeElement
    const oldOverflow = document.body.style.overflow
    element.showModal()
    document.body.style.overflow = 'hidden'
    return () => {
      element.close()
      document.body.style.overflow = oldOverflow
      if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
    }
  }, [])

  useLayoutEffect(() => {
    heading.current.focus({ preventScroll: true })
    dialog.current.scrollTop = 0
    if (answer.current) answer.current.scrollTop = 0
  }, [step])

  function submit(event) {
    event.preventDefault()
    if (!canContinue) return
    if (step === questionCount) setAdventure('loading')
    else setStep(step + 1)
  }

  return (
    <main id="main-content" className="immersive-scene learning-precheck" aria-label="사전 학습 체크">
      <img className="scene-landscape" src={background} alt="" />
      <dialog ref={dialog}
        className={'forest-panel precheck-form' + (step === 0 ? ' precheck-intro' : '') + (adventure === 'customize' ? ' adventure-wide' : '')}
        aria-labelledby={id + '-title'} aria-describedby={step === 0 ? id + '-description' : undefined}
        onCancel={(event) => event.preventDefault()}>
        {adventure ? (
          <LearningAdventure stage={adventure} onStage={setAdventure} onStart={onComplete} labelId={id + '-title'} results={areaResults(scores)} />
        ) : <form className={question ? 'precheck-question' : undefined} onSubmit={submit} autoComplete="off">
          {question ? (
            <>
              <header className="precheck-progress">
                <div><span>학습 준비</span><span aria-hidden="true">{step} / {questionCount}</span></div>
                <div className="precheck-track" role="progressbar" aria-label="학습 준비 진행 단계"
                  aria-valuemin={0} aria-valuemax={questionCount} aria-valuenow={step}>
                  <span style={{ width: (step / questionCount * 100) + '%' }} />
                </div>
              </header>
              <h1 ref={heading} id={id + '-title'} tabIndex={-1}>{question.title}</h1>
              <div ref={answer} className="precheck-answer" role={step === 1 || step === 3 ? 'radiogroup' : undefined}
                aria-labelledby={step === 1 || step === 3 ? id + '-title' : undefined}>
                {step === 1 && <RadioCards name={id + '-reading'} options={readingOptions} value={reading} onChange={setReading} />}
                {step === 2 && (
                  <>
                    <div className="precheck-time">
                      <div className="precheck-time-value">
                        <span className="precheck-choice-icon"><Clock3 size={24} aria-hidden="true" /></span>
                        <input type="number" inputMode="numeric" min="1" step="1" placeholder="10"
                          aria-label="집중 시간 (분)" disabled={unknownTime} value={focusTime}
                          onChange={(event) => setFocusTime(event.target.value)} />
                        <span>분</span>
                      </div>
                      <div className="precheck-chips" role="group" aria-label="집중 시간 빠른 선택">
                        {presets.map((value) => (
                          <button type="button" key={value} disabled={unknownTime}
                            aria-pressed={!unknownTime && focusTime === value} onClick={() => setFocusTime(value)}>
                            {value}분
                          </button>
                        ))}
                      </div>
                    </div>
                    <label className="precheck-check">
                      <input type="checkbox" checked={unknownTime} onChange={(event) => setUnknownTime(event.target.checked)} />
                      잘 모르겠어요.
                    </label>
                  </>
                )}
                {step === 3 && <RadioCards name={id + '-expression'} options={expressionOptions} value={expression} onChange={setExpression} />}
                {step === 4 && (
                  <>
                    <textarea rows={4} placeholder="불편해하는 대상을 입력해 주세요" aria-labelledby={id + '-title'}
                      disabled={none} value={discomfort} onChange={(event) => setDiscomfort(event.target.value)} />
                    <label className="precheck-check">
                      <input type="checkbox" checked={none} onChange={(event) => {
                        setNone(event.target.checked)
                        if (event.target.checked) setDiscomfort('')
                      }} />
                      특별히 없어요.
                    </label>
                  </>
                )}
                {rating && (
                  <div className="precheck-scale">
                    <div className="precheck-scale-labels" aria-hidden="true">
                      <span>도움이 필요해요</span><span>스스로 할 수 있어요</span>
                    </div>
                    <div className="precheck-scale-points" role="radiogroup" aria-labelledby={id + '-title'}>
                      {ratings.map(({ value, label, detail }) => (
                        <label key={value} className={value === 'unknown' ? 'precheck-scale-unknown' : 'precheck-scale-point'}>
                          <input type="radio" name={id + '-rating-' + ratingIndex}
                            aria-label={label} aria-description={detail}
                            checked={scores[ratingIndex] === value}
                            onChange={() => setScores({ ...scores, [ratingIndex]: value })} />
                          <span aria-hidden="true">{value === 'unknown' ? label : value}</span>
                        </label>
                      ))}
                    </div>
                    <p className="precheck-scale-feedback" aria-live="polite">
                      {ratings.find(({ value }) => value === scores[ratingIndex])?.detail}
                    </p>
                  </div>
                )}
              </div>
              {rating && (
                <div className="precheck-scale-guide-slot">
                  <button type="button" className="precheck-scale-guide-trigger" aria-haspopup="dialog"
                    onClick={(event) => {
                      event.currentTarget.focus({ preventScroll: true })
                      scoreGuide.current.showModal()
                    }}>점수 기준 보기</button>
                </div>
              )}
            </>
          ) : (
            <div className="precheck-summary">
              <div className="precheck-friends" aria-hidden="true">
                {introFriends.map((friend) => <img key={friend} src={import.meta.env.BASE_URL + 'art/' + friend + '.webp'} alt="" />)}
              </div>
              <h1 ref={heading} id={id + '-title'} tabIndex={-1}>
                학습을 시작하기 전에<br />아름이에 대해 알려주세요!
              </h1>
              <p id={id + '-description'} className="precheck-description">
                아름이에게 꼭 맞는 학습을 준비할 수 있도록 보호자님께 몇 가지 질문을 드릴게요.
              </p>
              <p className="precheck-meta">총 {questionCount}문항 · 최근 4주간의 행동을 기준으로 답해 주세요.</p>
            </div>
          )}
          <footer className={'precheck-footer' + (question ? '' : ' precheck-footer-single')}>
            {question && (
              <button type="button" className="forest-panel-secondary precheck-back" onClick={() => setStep(step - 1)}>
                <ArrowLeft size={18} aria-hidden="true" /> 이전
              </button>
            )}
            <button type="submit" className="forest-panel-primary" disabled={!canContinue}>
              {step === 0 ? '시작하기' : step === questionCount ? '결과보기' : '다음 질문'}
              {step === questionCount ? <Check size={18} aria-hidden="true" /> : <ArrowRight size={18} aria-hidden="true" />}
            </button>
          </footer>
        </form>}
        {rating && !adventure && (
          <dialog ref={scoreGuide} className="forest-panel precheck-scale-guide" aria-labelledby={id + '-score-guide'}
            onCancel={(event) => event.stopPropagation()}>
            <h2 id={id + '-score-guide'}>점수 기준</h2>
            <dl>
              {ratings.map(({ label, detail }) => (
                <div key={label}><dt>{label}</dt><dd>{detail}</dd></div>
              ))}
            </dl>
            <button type="button" className="forest-panel-primary" onClick={() => scoreGuide.current.close()}>닫기</button>
          </dialog>
        )}
      </dialog>
    </main>
  )
}
