import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Ban, Check, Pencil } from 'lucide-react'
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

export function LearningAdventure({ stage, onStage, onStart, onFinishResult, labelId, results, initialFriend }) {
  const [friend, setFriend] = useState(initialFriend?.id ?? null)
  const [headwear, setHeadwear] = useState(initialFriend?.headwear ?? null)
  const [charm, setCharm] = useState(initialFriend?.charm ?? null)
  const [nickname, setNickname] = useState(initialFriend?.nickname ?? '')
  // 꾸미기: 이름표 고치기(연필) 중인지, 오른쪽 탭('headwear' 머리 장식 / 'charm' 가방 장식)
  const [editingName, setEditingName] = useState(false)
  const [tab, setTab] = useState('headwear')
  const pencil = useRef(null)
  const returnToPencil = useRef(false)
  useEffect(() => {
    if (editingName || !returnToPencil.current) return
    returnToPencil.current = false
    pencil.current?.focus()
  }, [editingName])
  function finishName({ focusPencil = false } = {}) {
    if (focusPencil) returnToPencil.current = true
    setNickname((value) => value.trim())
    setEditingName(false)
  }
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
      // 분석 중: 아이콘·그림 없이 한 줄과 진행 막대만
      <section className="adventure-center adventure-loading">
        <h1 {...titleProps}>아이에게 맞는 학습을 준비하고 있어요</h1>
        <div className="precheck-track adventure-load-track" aria-hidden="true"
          style={{ '--adventure-duration': loadingMs + 'ms' }}><span /></div>
      </section>
    )
  }

  return (
    <section className={'learning-adventure adventure-' + stage}>
      {stage === 'result' && (
        <div className="adventure-center">
          <h1 {...titleProps}>진단 결과</h1>
          <dl className="adventure-results">
            {results.map(({ name, level }, index) => (
              <div key={name} className="adventure-result-cell">
                <dt>{name}</dt>
                <dd>
                  {/* 배지에 레벨이 있으니 점수 줄은 두지 않는다(미확인만 글자로). 세 배지가 0.15초 간격으로 서서히 */}
                  <div className="adventure-result-badge" data-level={level ?? '–'}
                    role={level === null ? undefined : 'img'} aria-label={level === null ? undefined : '레벨 ' + level}
                    aria-hidden={level === null ? 'true' : undefined}
                    style={{ '--badge-delay': (index * 150) + 'ms' }}>
                    {level === 2 && (
                      <img src={import.meta.env.BASE_URL + 'art/level-2-badge.webp'} width={384} height={256} alt="" />
                    )}
                  </div>
                  {level === null && <span>미확인</span>}
                </dd>
              </div>
            ))}
          </dl>
          <p className="adventure-result-note">{onFinishResult ? '자가진단테스트에서 영역별 레벨을 확인할 수 있어요.' : '레벨에 맞게 학습 난이도를 조절해요.'}</p>
        </div>
      )}
      {stage === 'choose' && (
        <>
          <header className="adventure-center">
            <h1 {...titleProps}>함께할 친구를 골라요</h1>
          </header>
          <div className="adventure-friends" role="radiogroup" aria-labelledby={labelId}>
            {friends.map((option) => (
              <label key={option.id} className={'adventure-friend' + (option.id === friend ? ' is-selected' : '')}>
                {/* 이름 글자는 두지 않고 그림만 크게. 화면 읽기용 이름은 aria-label */}
                <input type="radio" name={labelId + '-friend'} value={option.id} aria-label={option.name}
                  checked={option.id === friend} onChange={() => setFriend(option.id)} />
                <FriendArt friend={option} />
              </label>
            ))}
          </div>
        </>
      )}
      {stage === 'customize' && (
        <>
          <header className="adventure-center">
            <h1 {...titleProps}>친구를 꾸며요</h1>
          </header>
          {/* 가운데: 왼쪽 미리보기 / 오른쪽 장식 고르기, 같은 크기의 밝은 상자 두 개 */}
          <div className="adventure-studio">
            <figure className="adventure-preview">
              <div className="adventure-stand">
                <FriendLook friend={{ ...selected, image: import.meta.env.BASE_URL + 'art/' + selected.id + '.webp', headwear, charm }} />
              </div>
              {/* 이름표: 지금 이름(비어 있으면 고른 친구 이름) + 연필. 연필을 누르면 그 자리에서 입력,
                  Enter나 바깥을 누르면 저장하고 이름표로 돌아간다. 비워서 저장하면 기본 이름. */}
              <figcaption className="adventure-nametag-area">
              {/* 이름표 자리(높이 고정): 고치는 중에는 같은 자리에 입력칸 + 체크 버튼, 다른 요소는 움직이지 않는다 */}
              <div className="adventure-nametag">
                {editingName ? (
                  <>
                    <input className="adventure-name" autoFocus value={nickname} aria-label="친구 이름"
                      onChange={(event) => setNickname(event.target.value)}
                      onBlur={() => finishName()}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' || event.key === 'Escape') {
                          event.preventDefault()
                          event.stopPropagation()
                          finishName({ focusPencil: true })
                        }
                      }}
                      placeholder="이름 입력" maxLength={12} autoComplete="off" spellCheck={false} />
                    <button type="button" className="adventure-name-edit adventure-name-done" aria-label="이름 저장"
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={(event) => finishName({ focusPencil: event.detail === 0 })}>
                      <Check size={22} aria-hidden="true" />
                    </button>
                  </>
                ) : (
                  <>
                    <span>{nickname.trim() || selected.name}</span>
                    <button ref={pencil} type="button" className="adventure-name-edit" aria-label="이름 바꾸기"
                      onClick={() => setEditingName(true)}>
                      <Pencil size={20} aria-hidden="true" />
                    </button>
                  </>
                )}
              </div>
              <p className="adventure-name-hint">연필을 누르면 이름을 바꿀 수 있어요</p>
              </figcaption>
            </figure>
            <div className="adventure-inventory">
              <div className="adventure-tabs" role="tablist" aria-label="장식 종류">
                {[['headwear', '머리 장식'], ['charm', '가방 장식']].map(([value, label]) => (
                  <button key={value} type="button" role="tab" id={labelId + '-tab-' + value}
                    aria-selected={tab === value} aria-controls={labelId + '-tabpanel'}
                    onClick={() => setTab(value)}>{label}</button>
                ))}
              </div>
              <div className="adventure-tabpanel" role="tabpanel" id={labelId + '-tabpanel'}
                aria-labelledby={labelId + '-tab-' + tab}>
                <AccessoryChoices headwear={headwear} charm={charm} onHeadwear={setHeadwear} onCharm={setCharm} only={tab}
                  noneIcon={<Ban className="studio-none-icon" aria-hidden="true" />} />
              </div>
            </div>
          </div>
        </>
      )}
      <footer className={'precheck-footer' + (stage === 'result' ? ' precheck-footer-single'
        : initialFriend ? ' adventure-guardian-actions' : '')}>
        {stage !== 'result' && !(stage === 'choose' && initialFriend) && (
          <button type="button" className="forest-panel-secondary"
            onClick={() => onStage(stage === 'customize' ? 'choose' : 'result')}>
            {stage === 'customize' && initialFriend ? '친구 바꾸기' : '이전'}
          </button>
        )}
        <button type="button" className="forest-panel-primary" disabled={stage === 'choose' && !selected}
          onClick={stage === 'result' && onFinishResult ? onFinishResult
            : () => stage === 'customize' ? onStart({ friendId: friend, friendHeadwear: headwear, friendCharm: charm, friendNickname: nickname.trim() }) : onStage(stage === 'result' ? 'choose' : 'customize')}>
          {stage === 'result' ? (onFinishResult ? '완료' : '함께할 캐릭터 선택하기')
            : stage === 'choose' ? '이 친구로 할래요' : initialFriend ? '꾸미기 완료' : '산책 시작하기'}
        </button>
      </footer>
    </section>
  )
}
