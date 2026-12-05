import { useId, useLayoutEffect, useRef, useState } from 'react'
import {
  ArrowLeft, ArrowRight, BookOpen, Check, Clock3, Hand, MessageCircle, MessagesSquare, Type,
} from 'lucide-react'
import './learning-precheck.css'

const readingOptions = [
  { icon: BookOpen, text: '아직 한글을 읽기 어려워요.' },
  { icon: Type, text: '간단한 단어를 읽을 수 있어요.' },
  { icon: BookOpen, text: '문장을 읽을 수 있어요.' },
]
const expressionOptions = [
  { icon: Hand, text: '몸짓이나 그림 등으로 표현해요.' },
  { icon: Type, text: '주로 단어로 표현해요.' },
  { icon: MessageCircle, text: '간단한 문장으로 표현해요.' },
  { icon: MessagesSquare, text: '긴 문장으로 표현할 수 있어요.' },
]
const introFriends = ['lion', 'rabbit', 'bear']
const presets = ['5', '10', '15', '20']
const questions = [
  { title: '아름이는 한글을 어느 정도 읽을 수 있나요?', description: '평소 그림책이나 낱말을 읽는 모습을 떠올려 주세요.' },
  { title: '아름이가 한 번에 집중할 수 있는 시간은 어느 정도인가요?', description: '평소 학습 활동을 기준으로 입력해 주세요.' },
  { title: '아름이는 자신의 생각을 어떻게 표현하나요?', description: '평소 가장 자주 사용하는 표현 방법을 골라 주세요.' },
  { title: '아름이가 불편해하거나 피하고 싶어 하는 것이 있나요?', description: '아름이가 편안하게 학습할 수 있도록 참고할게요.' },
]
const questionCount = questions.length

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
  const [reading, setReading] = useState('')
  const [focusTime, setFocusTime] = useState('')
  const [unknownTime, setUnknownTime] = useState(false)
  const [expression, setExpression] = useState('')
  const [discomfort, setDiscomfort] = useState('')
  const [none, setNone] = useState(false)
  const dialog = useRef(null)
  const heading = useRef(null)
  const id = useId()
  const question = questions[step - 1]
  const complete = step > questionCount
  const validTime = /^[1-9]\d*$/.test(focusTime) && Number.isSafeInteger(Number(focusTime))
  const canContinue = [true, reading, unknownTime || validTime, expression, none || discomfort.trim(), true][step]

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
  }, [step])

  function submit(event) {
    event.preventDefault()
    if (!canContinue) return
    if (complete) onComplete()
    else setStep(step + 1)
  }

  return (
    <main id="main-content" className="immersive-scene learning-precheck" aria-label="사전 학습 체크">
      <img className="scene-landscape" src={background} alt="" />
      <dialog ref={dialog} className={'forest-panel precheck-form' + (step === 0 ? ' precheck-intro' : '')} aria-labelledby={id + '-title'}
        aria-describedby={id + '-description'} onCancel={(event) => event.preventDefault()}>
        <form onSubmit={submit} autoComplete="off">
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
              <p id={id + '-description'} className="precheck-description">{question.description}</p>
              <div className="precheck-answer" role={step === 1 || step === 3 ? 'radiogroup' : undefined}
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
                    <textarea rows={4} placeholder="예) 큰 소리, 특정 동물이나 단어 등" aria-labelledby={id + '-title'}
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
              </div>
            </>
          ) : (
            <div className="precheck-summary">
              {complete ? (
                <span className="precheck-complete-icon"><Check size={32} aria-hidden="true" /></span>
              ) : (
                <div className="precheck-friends" aria-hidden="true">
                  {introFriends.map((friend) => <img key={friend} src={import.meta.env.BASE_URL + 'art/' + friend + '.webp'} alt="" />)}
                </div>
              )}
              <h1 ref={heading} id={id + '-title'} tabIndex={-1}>
                {complete ? '학습 준비가 완료되었어요!' : <>학습을 시작하기 전에<br />아름이에 대해 알려주세요!</>}
              </h1>
              <p id={id + '-description'} className="precheck-description">
                {complete ? '이제 아름이와 함께 오늘의 학습을 시작해 볼까요?' : <>아름이에게 꼭 맞는 학습을 준비할 수 있도록<br className="precheck-wide-break" /> 보호자님께 몇 가지 질문을 드릴게요.</>}
              </p>
              {!complete && <p className="precheck-meta">총 4문항 · 약 1분 소요</p>}
            </div>
          )}
          <footer className={'precheck-footer' + (question ? '' : ' precheck-footer-single')}>
            {question && (
              <button type="button" className="forest-panel-secondary" onClick={() => setStep(step - 1)}>
                <ArrowLeft size={18} aria-hidden="true" /> 이전
              </button>
            )}
            <button type="submit" className="forest-panel-primary" disabled={!canContinue}>
              {complete ? '학습 시작하기' : step === 0 ? '시작하기' : step === questionCount ? '완료하기' : '다음 질문'}
              {step === questionCount ? <Check size={18} aria-hidden="true" /> : <ArrowRight size={18} aria-hidden="true" />}
            </button>
          </footer>
        </form>
      </dialog>
    </main>
  )
}
