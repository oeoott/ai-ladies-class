import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  ArrowLeft, ArrowRight, Backpack, Check, CircleOff, Compass, Crown, Flower2, Glasses, Leaf,
  Ribbon, Shirt, Sparkles, Star, Sun,
} from 'lucide-react'
import { headwearImage } from './FriendLook.jsx'
import './learning-adventure.css'

const loadingMs = 2000
const friends = [
  { id: 'lion', name: '라온이' },
  { id: 'rabbit', name: '보리' },
  { id: 'bear', name: '두리' },
]

const inventory = [
  { label: '모자', icon: Crown, items: [
    ['없음', CircleOff], ['밀짚모자', Sun, 'sky-hat'], ['탐험 모자', Compass],
    ['꽃 왕관', Flower2], ['베레모', Crown], ['리본', Ribbon],
  ] },
  { label: '의상', icon: Shirt, items: [
    ['기본 의상', Shirt], ['탐험가 조끼', Compass], ['멜빵바지', Shirt],
    ['니트', Shirt], ['망토', Sparkles], ['스카프', Ribbon],
  ] },
  { label: '액세서리', icon: Backpack, items: [
    ['없음', CircleOff], ['작은 가방', Backpack], ['안경', Glasses],
    ['나비넥타이', Ribbon], ['꽃 장식', Flower2, 'flower-pin'], ['별 장식', Star],
  ] },
]

function FriendArt({ friend }) {
  return <img src={import.meta.env.BASE_URL + 'art/' + friend.id + '.webp'} alt="" />
}

export function LearningAdventure({ stage, onStage, onStart, labelId }) {
  const [friend, setFriend] = useState(null)
  const [category, setCategory] = useState(0)
  const [items, setItems] = useState({})
  const heading = useRef(null)
  const tabs = useRef([])
  const selected = friends.find((option) => option.id === friend)
  const group = inventory[category]

  useLayoutEffect(() => {
    heading.current.focus({ preventScroll: true })
    heading.current.closest('dialog').scrollTop = 0
  }, [stage])

  useEffect(() => {
    if (stage !== 'loading') return
    const timer = window.setTimeout(() => onStage('result'), loadingMs)
    return () => window.clearTimeout(timer)
  }, [stage, onStage])

  function moveTab(event, index) {
    const target = {
      ArrowLeft: (index + inventory.length - 1) % inventory.length,
      ArrowRight: (index + 1) % inventory.length,
      Home: 0,
      End: inventory.length - 1,
    }[event.key]
    if (target === undefined) return
    event.preventDefault()
    setCategory(target)
    tabs.current[target]?.focus()
  }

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
          <h1 {...titleProps}>아름이의 학습 레벨은</h1>
          <div className="adventure-level">
            <Star className="adventure-level-star" size={20} aria-hidden="true" />
            <span>LEVEL</span><strong>2</strong>
            <Leaf className="adventure-level-leaf" size={24} aria-hidden="true" />
          </div>
          <p className="adventure-result-line">입니다!</p>
          <p>이제 아름이에게 맞는 학습을 시작해 볼까요?</p>
          <p className="adventure-example">예시 학습 레벨</p>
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
              <FriendArt friend={selected} />
              <figcaption>{selected.name}</figcaption>
            </figure>
            <div className="adventure-inventory">
              <div className="adventure-tabs" role="tablist" aria-label="꾸미기 카테고리">
                {inventory.map(({ label, icon: Icon }, index) => (
                  <button key={label} type="button" role="tab" ref={(element) => { tabs.current[index] = element }}
                    id={labelId + '-tab-' + index} aria-controls={labelId + '-items'} aria-selected={category === index}
                    tabIndex={category === index ? 0 : -1}
                    onClick={() => setCategory(index)} onKeyDown={(event) => moveTab(event, index)}>
                    <Icon size={18} aria-hidden="true" /> {label}
                  </button>
                ))}
              </div>
              <div className="adventure-items" role="tabpanel" id={labelId + '-items'} aria-labelledby={labelId + '-tab-' + category}>
                {group.items.map(([name, Icon, image]) => (
                  <button key={name} type="button" aria-pressed={items[category] === name}
                    onClick={() => setItems((current) => ({ ...current, [category]: name }))}>
                    <span className="adventure-item-art">
                      {image ? <img src={headwearImage(image)} alt="" /> : <Icon size={28} aria-hidden="true" />}
                    </span>
                    <span>{name}</span>
                    <Check className="adventure-selected" size={16} aria-hidden="true" />
                  </button>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
      <footer className={'precheck-footer' + (stage === 'result' ? ' precheck-footer-single' : '')}>
        {stage !== 'result' && (
          <button type="button" className="forest-panel-secondary"
            onClick={() => onStage(stage === 'customize' ? 'choose' : 'result')}>
            <ArrowLeft size={18} aria-hidden="true" /> 이전
          </button>
        )}
        <button type="button" className="forest-panel-primary" disabled={stage === 'choose' && !selected}
          onClick={() => stage === 'customize' ? onStart() : onStage(stage === 'result' ? 'choose' : 'customize')}>
          {stage === 'result' ? '나의 캐릭터 선택하기' : stage === 'choose' ? '이 친구로 할래요!' : '모험 시작하기!'}
          <ArrowRight size={18} aria-hidden="true" />
        </button>
      </footer>
    </section>
  )
}
