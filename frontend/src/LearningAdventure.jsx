import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Leaf } from 'lucide-react'
import { FriendLook } from './FriendLook.jsx'
import { AccessoryChoices } from './FriendStudio.jsx'
import './learning-adventure.css'

const loadingMs = 2000
const friends = [
  { id: 'lion', name: '라온' },
  { id: 'rabbit', name: '보리' },
  { id: 'bear', name: '두리' },
]

function FriendArt({ friend }) {
  return <img src={import.meta.env.BASE_URL + 'art/' + friend.id + '.webp'} alt="" />
}

export function LearningAdventure({ stage, onStage, onStart, labelId, results }) {
  const [friend, setFriend] = useState(null)
  const [headwear, setHeadwear] = useState(null)
  const [charm, setCharm] = useState(null)
  const [nickname, setNickname] = useState('')
  const heading = useRef(null)
  const selected = friends.find((option) => option.id === friend)

  useLayoutEffect(() => {
    heading.current.focus({ preventScroll: true })
    heading.current.closest('dialog').scrollTop = 0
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
          <h1 {...titleProps}>보호자 자가 진단 결과</h1>
          <dl className="adventure-results">
            {results.map(({ name, level, total }, index) => (
              <div key={name} className="adventure-result-cell">
                <dt>{name}</dt>
                <dd>
                  <div className="adventure-result-badge" data-level={level ?? '–'} aria-hidden="true"
                    style={{ '--badge-delay': (160 + index * 320) + 'ms' }}>
                    {level === 2 && (
                      <img src={import.meta.env.BASE_URL + 'art/level-2-badge.webp'} width={384} height={256} alt="" />
                    )}
                  </div>
                  <span>{level === null ? '미확인' : `레벨 ${level} · ${total}/20점`}</span>
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      {stage === 'choose' && (
        <>
          <header className="adventure-center">
            <h1 {...titleProps}>함께할 친구를 골라볼까요?</h1>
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
              <FriendLook friend={{ ...selected, image: import.meta.env.BASE_URL + 'art/' + selected.id + '.webp', headwear, charm }} />
              <figcaption>{nickname.trim() || selected.name}</figcaption>
            </figure>
            <div className="adventure-inventory">
              <AccessoryChoices headwear={headwear} charm={charm} onHeadwear={setHeadwear} onCharm={setCharm} />
            </div>
          </div>
          <div className="studio-name">
            <label htmlFor={labelId + '-nickname'}>캐릭터 이름 <span>(선택)</span></label>
            <input id={labelId + '-nickname'} value={nickname} onChange={(event) => setNickname(event.target.value)}
              placeholder={selected.name} maxLength={12} autoComplete="off" spellCheck={false} />
          </div>
        </>
      )}
      <footer className={'precheck-footer' + (stage === 'result' ? ' precheck-footer-single' : '')}>
        {stage !== 'result' && (
          <button type="button" className={'forest-panel-secondary' + (stage === 'customize' ? ' precheck-back' : '')}
            onClick={() => onStage(stage === 'customize' ? 'choose' : 'result')}>
            <ArrowLeft size={18} aria-hidden="true" /> 이전
          </button>
        )}
        <button type="button" className="forest-panel-primary" disabled={stage === 'choose' && !selected}
          onClick={() => stage === 'customize' ? onStart({ friendId: friend, friendHeadwear: headwear, friendCharm: charm, friendNickname: nickname.trim() }) : onStage(stage === 'result' ? 'choose' : 'customize')}>
          {stage === 'result' ? '나의 캐릭터 선택하기' : stage === 'choose' ? '이 친구로 할래요!' : '모험 시작하기!'}
          <ArrowRight size={18} aria-hidden="true" />
        </button>
      </footer>
    </section>
  )
}
