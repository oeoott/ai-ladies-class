import { CharmShape, charmName, headwearImage, headwearName } from './FriendLook.jsx'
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
