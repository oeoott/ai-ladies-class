import { useId, useState } from 'react'
import { CharmShape, FriendLook, charmName, headwearImage, headwearName } from './FriendLook.jsx'
import './friend-studio.css'

const charms = [null, 'leaf', 'star', 'flower']
const headwearOptions = [null, 'sky-hat', 'flower-pin']

// About how wide a label is, in em: a Hangul syllable a little under 1, a space and Latin letters less (measured in the app font).
export const labelWidth = (label) => [...label].reduce((sum, ch) => sum + (/\s/.test(ch) ? 0.28 : /[ㄱ-힣]/.test(ch) ? 0.92 : 0.6), 0.2)

// The label stays on one line: a long name gets smaller letters (friend-studio.css), never a shorter name.
export function StudioChoice({ selected, label, onClick, children, showCheck = true }) {
  return (
    <button type="button" className="studio-choice" aria-pressed={selected} onClick={onClick}>
      <span className="studio-choice-art">{children}</span>
      <span className="studio-choice-label" style={{ '--label-em': labelWidth(label) }}>{label}</span>
      {selected && showCheck && <span className="studio-choice-check" aria-hidden="true">✓</span>}
    </button>
  )
}

// only: 'headwear' 또는 'charm'이면 그 묶음만 (학습 진단 뒤 친구 꾸미기의 탭). 없으면 두 묶음 다.
// noneIcon: '없음' 칸에 둘 그림(주면 다른 칸과 같은 자리에). 없으면 '없음'은 글자만.
export function AccessoryChoices({ headwear, charm, onHeadwear, onCharm, only, noneIcon = null }) {
  return (
    <>
    {only !== 'charm' && <fieldset className="studio-group">
      <legend>머리 장식</legend>
      <div className="studio-choices">
        {headwearOptions.map((option) => (
          <StudioChoice showCheck={false} key={option ?? 'none'} selected={headwear === option} label={option ? headwearName(option) : '없음'}
            onClick={() => onHeadwear(option)}>
            {option ? <img src={headwearImage(option)} alt="" /> : noneIcon}
          </StudioChoice>
        ))}
      </div>
    </fieldset>}
    {only !== 'headwear' && <fieldset className="studio-group">
      <legend>가방 장식</legend>
      <div className="studio-choices">
        {charms.map((option) => (
          <StudioChoice showCheck={false} key={option ?? 'none'} selected={charm === option} label={option ? charmName(option) : '없음'}
            onClick={() => onCharm(option)}>
            {option ? <svg viewBox="-32 -32 64 64" aria-hidden="true"><CharmShape charm={option} /></svg> : noneIcon}
          </StudioChoice>
        ))}
      </div>
    </fieldset>}
    </>
  )
}

export function FriendStudio({ friend, friends, onFriend, submitLabel = '꾸미기 완료' }) {
  const [id, setId] = useState(friend.id)
  const [headwear, setHeadwear] = useState(friend.headwear || null)
  const [charm, setCharm] = useState(friend.charm || null)
  const [name, setName] = useState(friend.nickname || '')
  const animal = friends.find((entry) => entry.id === id) || friends[0]
  const field = useId()

  if (!animal) return null

  const nickname = name.trim()
  return (
    <form className="friend-studio" onSubmit={(event) => {
      event.preventDefault()
      onFriend(animal.id, { charm, headwear, nickname })
    }}>
      <figure className="studio-portrait">
        <FriendLook friend={{ ...animal, charm, headwear }} className="studio-friend"
          alt={animal.species + (headwear ? ', ' + headwearName(headwear) : '') + (charm ? ', ' + charmName(charm) + ' 가방 장식' : '')} />
        {/* The name tag shows only a name given here; an empty field hides it. */}
        {nickname && <figcaption>{nickname}</figcaption>}
      </figure>
      <div className="studio-controls">
        <fieldset className="studio-group">
          <legend>숲 친구</legend>
          <div className="studio-choices">
            {friends.map((option) => (
              <StudioChoice key={option.id} selected={id === option.id} label={option.species} onClick={() => setId(option.id)}>
                <FriendLook friend={option} />
              </StudioChoice>
            ))}
          </div>
        </fieldset>
        <AccessoryChoices headwear={headwear} charm={charm} onHeadwear={setHeadwear} onCharm={setCharm} />
      </div>
      <div className="studio-name">
        <label htmlFor={field}>이름 <span>(선택)</span></label>
        <input id={field} value={name} onChange={(event) => setName(event.target.value)}
          placeholder="이름을 지어 주세요" maxLength={12} autoComplete="off" spellCheck={false} />
      </div>
      <button type="submit" className="forest-panel-primary">{submitLabel}</button>
    </form>
  )
}
