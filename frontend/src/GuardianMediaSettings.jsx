import { Camera, Mic, ShieldCheck } from 'lucide-react'
import { ConsentSwitch } from './GuardianPrivacy.jsx'

const settings = [
  {
    key: 'camera',
    icon: Camera,
    title: '카메라 사용 동의',
    activity: '표정 거울',
    description: '아이의 얼굴을 화면에 비추어 다양한 감정의 표정을 연습할 수 있어요.',
    privacy: [
      '표정 분석은 기기 안에서 진행해요.',
      '영상과 얼굴 특징 정보는 서버나 Azure로 전송하거나 저장하지 않아요.',
      '표정 점수, 별, 연습 시간과 횟수 등 학습 결과만 저장해요.',
    ],
    enabled: '카메라를 활용한 표정 연습을 할 수 있어요.',
    disabled: '카메라 없이 그림을 보며 표정을 연습해요.',
  },
  {
    key: 'azure',
    icon: Mic,
    title: '음성 인식 Azure 전송 동의',
    activity: '동화 놀이',
    description: '아이가 동화 놀이에서 말로 답하면 음성을 글자로 변환하여 대화를 이어가요.',
    privacy: [
      '음성 인식을 위해 Microsoft Azure로 음성을 전송해요.',
      '두들은 아이의 음성 원본을 저장하지 않아요.',
      '개인정보를 가린 대화 문장을 학습 기록으로 저장할 수 있어요.',
    ],
    enabled: 'Azure 음성 인식 기능을 사용해요.',
    disabled: 'Azure로 음성을 전송하지 않아요. 기기 내 음성 인식을 지원하면 말로 답하고, 지원하지 않으면 그림을 골라 학습해요.',
  },
]

export function GuardianMediaSettings({ values, onChange, changed, onSave }) {
  return (
    <>
      <div className="guardian-media-content" role="region" aria-label="카메라 및 음성 설정 내용" tabIndex={0}>
        <div className="guardian-media-intro">
          <p>아이의 안전하고 편안한 학습을 위해 카메라와 음성 기능의 사용 여부를 설정해 주세요.</p>
          <p className="guardian-media-preview">시연 화면이에요. 여기서 바꾼 내용은 실제 동의에 적용되지 않아요.</p>
        </div>
        <div className="guardian-media-cards">
          {settings.map(({ key, icon: SettingIcon, title, activity, description, privacy, enabled, disabled }) => {
            const state = values[key]
            return (
              <section key={key} className="guardian-media-card" aria-label={title}>
                <header>
                  <span className="forest-panel-row-icon"><SettingIcon aria-hidden="true" /></span>
                  <div>
                    <h3>{title}</h3>
                    <p>{activity}</p>
                  </div>
                  <div className="guardian-media-switch">
                    <ConsentSwitch label={title} on={state === true} onChange={() => onChange(key, state !== true)} />
                    <span>{state === null ? '동의 확인 안 됨' : state ? '동의함' : '동의하지 않음'}</span>
                  </div>
                </header>
                <p>{description}</p>
                <div className="guardian-media-privacy">
                  <h4>개인정보는 이렇게 보호해요.</h4>
                  <ul>{privacy.map((line) => <li key={line}>{line}</li>)}</ul>
                </div>
                <p className="guardian-media-state" aria-live="polite">{state === true ? enabled : disabled}</p>
              </section>
            )
          })}
        </div>
        <div className="guardian-media-note">
          <ShieldCheck aria-hidden="true" />
          <div>
            <strong>언제든 변경할 수 있어요.</strong>
            <p>카메라와 Azure 음성 인식은 선택 동의 사항이에요. 동의하지 않아도 두들의 학습 콘텐츠를 이용할 수 있으며, 보호자 설정에서 언제든 동의 여부를 변경할 수 있어요.</p>
          </div>
        </div>
      </div>
      <footer className="guardian-media-footer">
        <button type="button" className="forest-panel-primary guardian-media-save" disabled={!changed} onClick={onSave}>
          설정 저장
        </button>
      </footer>
    </>
  )
}
