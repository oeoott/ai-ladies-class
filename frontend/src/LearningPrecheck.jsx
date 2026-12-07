import { useId, useLayoutEffect, useRef, useState } from 'react'
import { Check, Info } from 'lucide-react'
import { LearningAdventure } from './LearningAdventure.jsx'
import { Icon } from './PanelIcon.jsx'
import { childNameForms } from './JoyBlockTale.jsx'
import './learning-precheck.css'

const readingOptions = [
  { text: '한글을 읽지 못해요.' },
  { text: '간단한 단어를 읽을 수 있어요.' },
  { text: '문장을 읽고 이해할 수 있어요.' },
]
const expressionOptions = [
  { text: '말로 표현하기 어려워요.' },
  { text: '단어 단위로 표현할 수 있어요.' },
  { text: '간단한 문장으로 표현할 수 있어요.' },
  { text: '길고 복잡한 문장으로 표현할 수 있어요.' },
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
export const PRECHECK_AREA_NAMES = areas.map(({ name }) => name)
const questions = [...basicQuestions, ...ratedQuestions]
const questionCount = questions.length
const introChips = [questionCount + '문항', '보호자가 답해요']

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
      {options.map(({ text }) => (
        <label key={text} className="precheck-choice">
          <input type="radio" name={name} value={text} checked={value === text}
            onChange={() => onChange(text)} />
          <span>{text}</span>
          <span className="precheck-choice-state" aria-hidden="true"><Check size={14} /></span>
        </label>
      ))}
    </div>
  )
}

// '잘 모르겠어요'·'특별히 없어요': 선택 버튼의 작은 알약 모양, 오른쪽에 선택지와 같은 동그라미. 다시 누르면 해제.
function PrecheckToggle({ label, description, checked, onChange }) {
  return (
    <label className="precheck-toggle">
      <input type="checkbox" checked={checked} aria-description={description}
        onChange={(event) => onChange(event.target.checked)} />
      <span>{label}</span>
      <span className="precheck-choice-state" aria-hidden="true"><Check size={14} /></span>
    </label>
  )
}
// 선택지형 문항의 맨 마지막 선택지 (다른 선택지와 같은 크기)
const unknownOption = { text: '잘 모르겠어요' }

// 시작 안내 창: 숲 친구 세 마리(작게), 아이 이름이 들어간 제목, 설명 한 줄, 정보 칩, '질문 시작하기'.
export function LearningPrecheck({ background, onComplete, onResult, onReturn, childName = '' }) {
  const nameBase = (childNameForms(childName) || childNameForms('아름')).base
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
  // 답 칸이 넘쳐 아래에 더 있을 때만 true: 아래쪽을 살짝 흐리게(.has-more). 끝까지 내리면 false.
  const [more, setMore] = useState(false)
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

  useLayoutEffect(() => {
    const element = answer.current
    if (!element) return setMore(false)
    const update = () => setMore(element.scrollHeight - element.scrollTop - element.clientHeight > 1)
    update()
    element.addEventListener('scroll', update, { passive: true })
    const observer = globalThis.ResizeObserver ? new ResizeObserver(update) : null
    observer?.observe(element)
    for (const child of element.children) observer?.observe(child)
    return () => {
      element.removeEventListener('scroll', update)
      observer?.disconnect()
    }
  }, [step, adventure])

  function submit(event) {
    event.preventDefault()
    if (!canContinue) return
    if (step === questionCount) {
      onResult(areaResults(scores).map(({ level }) => level))
      setAdventure('loading')
    } else setStep(step + 1)
  }

  return (
    <main id="main-content" className="immersive-scene learning-precheck" aria-label="사전 학습 체크">
      <img className="scene-landscape" src={background} alt="" />
      <dialog ref={dialog}
        className={'forest-panel precheck-form' + (step === 0 ? ' precheck-intro' : '') + (adventure === 'customize' || adventure === 'choose' ? ' adventure-wide' : '') + (adventure ? ' adventure-stage-' + adventure : '')}
        aria-labelledby={id + '-title'} aria-describedby={step === 0 ? id + '-description' : undefined}
        onCancel={(event) => {
          event.preventDefault()
          onReturn?.()
        }}>
        {onReturn && (
          <button className="forest-panel-iconbtn precheck-retest-close" type="button" onClick={onReturn} aria-label="닫기">
            <Icon name="close" />
          </button>
        )}
        {adventure ? (
          <LearningAdventure stage={adventure} onStage={setAdventure} onStart={onComplete} onFinishResult={onReturn}
            labelId={id + '-title'} results={areaResults(scores)} />
        ) : <form className={question ? 'precheck-question' : undefined} onSubmit={submit} autoComplete="off">
          {question ? (
            <>
              {/* 위 칸: 진행 막대와 '1 / 16' */}
              <header className="precheck-progress">
                <div>
                  <span aria-hidden="true">{step} / {questionCount}</span>
                </div>
                <div className="precheck-track" role="progressbar" aria-label="학습 준비 진행 단계"
                  aria-valuemin={0} aria-valuemax={questionCount} aria-valuenow={step}>
                  <span style={{ width: (step / questionCount * 100) + '%' }} />
                </div>
              </header>
              {/* 가운데 칸: 질문과 답 묶음을 세로 가운데로 */}
              <div className="precheck-body">
              <div className="precheck-title">
                <h1 ref={heading} id={id + '-title'} tabIndex={-1}>{question.title}</h1>
                {/* 척도 문항만: 제목 바로 아래 왼쪽 작은 보조 텍스트 버튼 */}
                {rating && (
                  <button type="button" className="precheck-scale-guide-trigger" aria-haspopup="dialog"
                    onClick={(event) => {
                      event.currentTarget.focus({ preventScroll: true })
                      scoreGuide.current.showModal()
                    }}><Info size={18} aria-hidden="true" /> 점수 기준 보기</button>
                )}
              </div>
              <div ref={answer} className={'precheck-answer' + (more ? ' has-more' : '')} role={step === 1 || step === 3 ? 'radiogroup' : undefined}
                aria-labelledby={step === 1 || step === 3 ? id + '-title' : undefined}>
                {step === 1 && <RadioCards name={id + '-reading'} options={[...readingOptions, unknownOption]} value={reading} onChange={setReading} />}
                {step === 2 && (
                  <>
                    {/* '잘 모르겠어요'를 고르면 흐려진다. 다시 입력하거나 칩을 누르면 '잘 모르겠어요'가 풀린다. */}
                    <div className={'precheck-time' + (unknownTime ? ' is-muted' : '')}>
                      <div className="precheck-time-value">
                        <input type="number" inputMode="numeric" min="1" step="1" placeholder="10"
                          aria-label="집중 시간 (분)" value={focusTime}
                          onChange={(event) => { setFocusTime(event.target.value); setUnknownTime(false) }} />
                        <span>분</span>
                      </div>
                      <div className="precheck-chips" role="group" aria-label="집중 시간 빠른 선택">
                        {presets.map((value) => (
                          <button type="button" key={value}
                            aria-pressed={!unknownTime && focusTime === value}
                            onClick={() => { setFocusTime(value); setUnknownTime(false) }}>
                            {value}분
                          </button>
                        ))}
                      </div>
                    </div>
                  </>
                )}
                {step === 3 && <RadioCards name={id + '-expression'} options={[...expressionOptions, unknownOption]} value={expression} onChange={setExpression} />}
                {step === 4 && (
                  <>
                    <textarea rows={4} placeholder="불편해하는 대상을 입력해 주세요" aria-labelledby={id + '-title'}
                      className={none ? 'is-muted' : undefined} value={discomfort}
                      onChange={(event) => { setDiscomfort(event.target.value); setNone(false) }} />
                    <PrecheckToggle label="특별히 없어요" checked={none} onChange={(checked) => {
                      setNone(checked)
                      if (checked) setDiscomfort('')
                    }} />
                  </>
                )}
                {rating && (
                  <div className="precheck-scale">
                    {/* 위에서부터: 양 끝 설명 → 숫자 줄 → 고른 점수 설명(한 줄 고정 칸) → '잘 모르겠어요'.
                        '잘 모르겠어요'를 고르면 숫자 줄이 흐려지고, 숫자를 고르면 풀린다. */}
                    <div className={'precheck-scale-numbers' + (scores[ratingIndex] === 'unknown' ? ' is-muted' : '')}>
                      <div className="precheck-scale-labels" aria-hidden="true">
                        <span>도움이 필요해요</span><span>스스로 할 수 있어요</span>
                      </div>
                      <div className="precheck-scale-points" role="radiogroup" aria-labelledby={id + '-title'}>
                        {ratings.filter(({ value }) => value !== 'unknown').map(({ value, label, detail }) => (
                          <label key={value} className="precheck-scale-point">
                            <input type="radio" name={id + '-rating-' + ratingIndex}
                              aria-label={label} aria-description={detail}
                              checked={scores[ratingIndex] === value}
                              onChange={() => setScores({ ...scores, [ratingIndex]: value })} />
                            <span aria-hidden="true">{value}</span>
                          </label>
                        ))}
                      </div>
                    </div>
                    <p className="precheck-scale-feedback" aria-live="polite">
                      {ratings.find(({ value }) => value === scores[ratingIndex])?.detail}
                    </p>
                  </div>
                )}
              </div>
              </div>
            </>
          ) : (
            <div className="precheck-summary">
              <div className="precheck-intro-friends" aria-hidden="true">
                {introFriends.map((friend) => <img key={friend} src={import.meta.env.BASE_URL + 'art/' + friend + '.webp'} alt="" />)}
              </div>
              <h1 ref={heading} id={id + '-title'} tabIndex={-1}>{nameBase}에 대해 알려 주세요</h1>
              <p id={id + '-description'} className="precheck-description">
                아이에게 꼭 맞는 학습을 준비하기 위한 질문이에요.
              </p>
              <ul className="precheck-chips">
                {introChips.map((chip) => <li key={chip}>{chip}</li>)}
              </ul>
            </div>
          )}
          <footer className={'precheck-footer' + (question ? '' : ' precheck-footer-single')}>
            {question && (
              <button type="button" className="forest-panel-secondary precheck-back" onClick={() => setStep(step - 1)}>
                이전
              </button>
            )}
            {/* 집중 시간·척도 문항의 '잘 모르겠어요': 답과 떨어뜨려 '이전'과 '다음 질문' 한가운데 */}
            {step === 2 && <PrecheckToggle label="잘 모르겠어요" checked={unknownTime} onChange={setUnknownTime} />}
            {rating && (
              <PrecheckToggle label="잘 모르겠어요" description={ratings.find(({ value }) => value === 'unknown').detail}
                checked={scores[ratingIndex] === 'unknown'}
                onChange={(checked) => {
                  const next = { ...scores }
                  if (checked) next[ratingIndex] = 'unknown'
                  else delete next[ratingIndex]
                  setScores(next)
                }} />
            )}
            <button type="submit" className="forest-panel-primary" disabled={!canContinue}>
              {step === 0 ? '질문 시작하기' : step === questionCount ? '결과보기' : '다음 질문'}
              {step === questionCount && <Check size={18} aria-hidden="true" />}
            </button>
          </footer>
        </form>}
        {rating && !adventure && (
          <dialog ref={scoreGuide} className="forest-panel precheck-scale-guide" aria-labelledby={id + '-score-guide'}
            onCancel={(event) => event.stopPropagation()}>
            <h2 id={id + '-score-guide'}>점수 기준</h2>
            {/* 각 줄: 척도와 같은 초록 테두리 동그라미 숫자(미확인은 화면 버튼 이름 '잘 모르겠어요' 알약 배지) + 설명 */}
            <dl>
              {ratings.map(({ value, label, detail }) => (
                <div key={label} className={value === 'unknown' ? 'is-unknown' : undefined}>
                  <dt aria-label={value === 'unknown' ? '잘 모르겠어요' : label}>
                    <span aria-hidden="true">{value === 'unknown' ? '잘 모르겠어요' : value}</span>
                  </dt>
                  <dd>{detail}</dd>
                </div>
              ))}
            </dl>
            <button type="button" className="forest-panel-secondary" onClick={() => scoreGuide.current.close()}>닫기</button>
          </dialog>
        )}
      </dialog>
    </main>
  )
}
