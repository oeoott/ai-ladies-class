import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Check, Leaf } from 'lucide-react'
import { FriendLook, headwearImage, headwearName } from './FriendLook.jsx'
import './learning-adventure.css'

const loadingMs = 2000
const friends = [
  { id: 'lion', name: '라온이' },
  { id: 'rabbit', name: '보리' },
  { id: 'bear', name: '두리' },
]

const headwearOptions = ['straw-hat', 'flower-pin']

function FriendArt({ friend }) {
  return <img src={import.meta.env.BASE_URL + 'art/' + friend.id + '.webp'} alt="" />
}

export function LearningAdventure({ stage, onStage, onStart, labelId }) {
  const [friend, setFriend] = useState(null)
  const [headwear, setHeadwear] = useState(null)
  const heading = useRef(null)
  const selected = friends.find((option) => option.id === friend)

  useLayoutEffect(() => {
    heading.current.focus({ preventScroll: true })
    const dialog = heading.current.closest('dialog')
    if (dialog) dialog.scrollTop = 0
    else window.scrollTo(0, 0)
  }, [stage])

  useEffect(() => {
    if (stage !== 'loading') return
    const timer = window.setTimeout(() => onStage('result'), loadingMs)
    return () => window.clearTimeout(timer)
  }, [stage, onStage])

  const titleProps = { ref: heading, id: labelId, tabIndex: -1 }

  if (stage === 'loading') {
    return (
      <section className="adventure-center adventure-loading">
        <span className="adventure-emblem"><Leaf size={36} aria-hidden="true" /></span>
        <h1 {...titleProps}>아름이의 학습 레벨을 분석하고 있어요!</h1>
        <p>아름이에게 꼭 맞는 학습을 준비하고 있어요.<br />잠시만 기다려 주세요.</p>
        <div className="precheck-track adventure-load-track" aria-hidden="true"
          style={{ '--adventure-duration': loadingMs + 'ms' }}><span /></div>
      </section>
    )
  }

  return (
    <section className={'learning-adventure adventure-' + stage}>
      {stage === 'result' && (
        <div className="adventure-center">
          <h1 {...titleProps} className="adventure-level" aria-label="학습 레벨 2">
            <img src={import.meta.env.BASE_URL + 'art/level-2-badge.png'} width={1536} height={1024} alt="" />
          </h1>
          <p>이제 아름이에게 맞는 학습을 시작해 볼까요?</p>
        </div>
      )}
      {stage === 'choose' && (
        <>
          <header className="adventure-center">
            <h1 {...titleProps}>함께 모험을 떠날 친구를 골라볼까요?</h1>
            <p>아름이와 함께할 특별한 친구를 선택해 주세요.</p>
          </header>
          <div className="adventure-friends" role="radiogroup" aria-labelledby={labelId}>
            {friends.map((option) => (
              <label key={option.id} className="adventure-friend">
                <input type="radio" name={labelId + '-friend'} value={option.id}
                  checked={option.id === friend} onChange={() => setFriend(option.id)} />
                <FriendArt friend={option} />
                <span>{option.name}</span>
                <Check className="adventure-selected" size={18} aria-hidden="true" />
              </label>
            ))}
          </div>
        </>
      )}
      {stage === 'customize' && (
        <>
          <header className="adventure-center">
            <h1 {...titleProps}>나만의 모험 친구 꾸미기</h1>
            <p>마음에 드는 아이템으로 친구를 꾸며주세요!</p>
          </header>
          <div className="adventure-studio">
            <figure className="adventure-preview">
              <FriendLook friend={{ ...selected, image: import.meta.env.BASE_URL + 'art/' + selected.id + '.webp', headwear }}
                alt={selected.name + (headwear ? ', ' + headwearName(headwear) : '')} />
              <figcaption>{selected.name}</figcaption>
            </figure>
            <div className="adventure-items" role="group" aria-label="머리 장식">
              {headwearOptions.map((option) => (
                <button key={option} type="button" aria-pressed={headwear === option}
                  onClick={() => setHeadwear((current) => current === option ? null : option)}>
                  <span className="adventure-item-art">
                    <img src={headwearImage(option)} data-headwear={option} alt="" />
                  </span>
                  <span>{headwearName(option)}</span>
                  <Check className="adventure-selected" size={16} aria-hidden="true" />
                </button>
              ))}
            </div>
          </div>
        </>
      )}
      <footer className={'precheck-footer' + (stage === 'result' ? ' precheck-footer-single' : '')}>
        {stage !== 'result' && (
          <button type="button" className="forest-panel-secondary"
            onClick={() => onStage(stage === 'customize' ? 'choose' : 'result')}>
            이전
          </button>
        )}
        <button type="button" className="forest-panel-primary" disabled={stage === 'choose' && !selected}
          onClick={() => stage === 'customize' ? onStart(selected.id, headwear) : onStage(stage === 'result' ? 'choose' : 'customize')}>
          {stage === 'result' ? '나의 캐릭터 선택하기' : stage === 'choose' ? '이 친구로 할래요!' : '모험 시작하기!'}
        </button>
      </footer>
    </section>
  )
}
