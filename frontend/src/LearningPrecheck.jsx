import { useId, useLayoutEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { Icon } from './PanelIcon.jsx'
import './learning-precheck.css'

const readingOptions = [
  '아직 한글을 읽기 어려워요.',
  '간단한 단어를 읽을 수 있어요.',
  '문장을 읽을 수 있어요.',
]
const expressionOptions = [
  '몸짓이나 그림 등으로 표현해요.',
  '주로 단어로 표현해요.',
  '간단한 문장으로 표현해요.',
  '긴 문장으로 표현할 수 있어요.',
]
const introFriends = ['lion', 'rabbit', 'bear']
const questionCount = 4

function RadioCards({ name, options, value, onChange }) {
  return (
    <div className="precheck-options">
      {options.map((option) => (
        <label key={option}>
          <input type="radio" name={name} value={option} checked={value === option}
            onChange={() => onChange(option)} />
          <span>{option}</span>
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
  const heading = useRef(null)
  const id = useId()
  const name = '아름이'
  const validTime = /^[1-9]\d*$/.test(focusTime) && Number.isSafeInteger(Number(focusTime))
  const canContinue = [true, reading, unknownTime || validTime, expression, none || discomfort.trim()][step]

  useLayoutEffect(() => {
    heading.current.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [step])

  function submit(event) {
    event.preventDefault()
    if (!canContinue) return
    if (step === questionCount) onComplete()
    else setStep(step + 1)
  }

  return (
    <main id="main-content" className="immersive-scene learning-precheck"
      aria-labelledby={step === 0 ? id + '-title' : undefined} aria-label={step > 0 ? '사전 학습 체크' : undefined}>
      <img className="scene-landscape" src={background} alt="" />
      <form className={`forest-panel precheck-form ${step === 0 ? 'precheck-intro' : 'precheck-question'}`}
        onSubmit={submit} autoComplete="off">
        {step === 0 && (
          <>
            <div className="precheck-intro-friends" aria-hidden="true">
              {introFriends.map((friend) => <img key={friend} src={import.meta.env.BASE_URL + `art/${friend}.webp`} alt="" />)}
            </div>
            <h1 ref={heading} id={id + '-title'} tabIndex={-1}>학습을 시작하기 전에 {name}에 대해 알려주세요!</h1>
          </>
        )}
        <div className="precheck-body">
          {step > 0 && (
            <progress aria-label="사전 체크 진행 단계" value={step} max={questionCount} />
          )}
          {step === 0 && (
            <div className="precheck-summary">
              <p>{name}에게 꼭 맞는 학습을 준비할 수 있도록 보호자님께 몇 가지 질문을 드릴게요.</p>
              <p className="forest-panel-note">총 4문항 · 약 1분 소요</p>
            </div>
          )}
          {step === 1 && (
              <fieldset>
                <legend ref={heading} tabIndex={-1}>Q1. {name}는 한글을 어느 정도 읽을 수 있나요?</legend>
                <RadioCards name={id + '-reading'} options={readingOptions} value={reading} onChange={setReading} />
              </fieldset>
          )}
          {step === 2 && (
              <fieldset>
                <legend ref={heading} tabIndex={-1}><label htmlFor={id + '-focus'}>Q2. {name}가 한 번에 집중할 수 있는 시간은 어느 정도인가요?</label></legend>
                <div className="precheck-time">
                  <p id={id + '-focus-note'} className="forest-panel-note">평소 학습 활동을 기준으로 입력해 주세요.</p>
                  <div className="precheck-minutes">
                    <input id={id + '-focus'} type="number" inputMode="numeric" min="1" step="1" placeholder="예) 10"
                      aria-describedby={id + '-focus-note'} disabled={unknownTime} value={focusTime}
                      onChange={(event) => setFocusTime(event.target.value)} />
                    <span>분</span>
                  </div>
                  <label className="precheck-check">
                    <input type="checkbox" checked={unknownTime} onChange={(event) => setUnknownTime(event.target.checked)} />
                    잘 모르겠어요.
                  </label>
                </div>
              </fieldset>
          )}
          {step === 3 && (
              <fieldset>
                <legend ref={heading} tabIndex={-1}>Q3. {name}는 자신의 생각을 어떻게 표현하나요?</legend>
                <RadioCards name={id + '-expression'} options={expressionOptions} value={expression} onChange={setExpression} />
              </fieldset>
          )}
          {step === 4 && (
              <fieldset>
                <legend ref={heading} tabIndex={-1}><label htmlFor={id + '-discomfort'}>Q4. {name}가 불편해하거나 피하고 싶어 하는 것이 있나요?</label></legend>
                <p id={id + '-discomfort-note'} className="forest-panel-note">{name}가 편안하게 학습할 수 있도록 참고할게요.</p>
                <textarea id={id + '-discomfort'} rows={3} placeholder="예) 큰 소리, 강아지, 특정 단어 등"
                  aria-describedby={id + '-discomfort-note'} disabled={none} value={discomfort}
                  onChange={(event) => setDiscomfort(event.target.value)} />
                <label className="precheck-check">
                  <input type="checkbox" checked={none} onChange={(event) => {
                    setNone(event.target.checked)
                    if (event.target.checked) setDiscomfort('')
                  }} />
                  없습니다.
                </label>
              </fieldset>
          )}
        </div>
        {step === 0 ? (
          <button type="submit" className="forest-panel-primary precheck-start">시작하기</button>
        ) : (
          <>
            <button type="button" className="forest-panel-secondary precheck-arrow precheck-arrow-back"
              aria-label="이전" onClick={() => setStep(step - 1)}>
              <Icon name="back" />
            </button>
            <button type="submit" className="forest-panel-primary precheck-arrow precheck-arrow-forward"
              aria-label={step === questionCount ? '완료하기' : '다음'} disabled={!canContinue}>
              {step === questionCount ? <Check aria-hidden="true" /> : <Icon name="next" />}
            </button>
          </>
        )}
      </form>
    </main>
  )
}
